"""Synthetic, local-only tests for calendar_events.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import calendar_events as ce


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "calendar_events.py")
EVENT_KEYS = [
    "id", "date", "title", "location", "start", "end",
    "allDay", "continues", "alarm",
]
REASONS = {"", "invalid", "permission", "missing", "unsupported", "limit", "failed"}


def _has_zone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


class CalendarEventsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name

    def tearDown(self) -> None:
        for root, dirs, files in os.walk(self.dir):
            for name in dirs:
                try:
                    os.chmod(os.path.join(root, name), 0o700)
                except OSError:
                    pass
            for name in files:
                try:
                    os.chmod(os.path.join(root, name), 0o600)
                except OSError:
                    pass
        self._tmp.cleanup()

    # -- fixture helpers -------------------------------------------------

    def put(self, name: str, text: str | bytes, *, crlf: bool = True) -> str:
        path = os.path.join(self.dir, name)
        parent = os.path.dirname(path)
        os.makedirs(parent, exist_ok=True)
        if isinstance(text, bytes):
            with open(path, "wb") as handle:
                handle.write(text)
            return path
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        if crlf:
            normalized = normalized.replace("\n", "\r\n")
        if not normalized.endswith("\n"):
            normalized += "\r\n" if crlf else "\n"
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(normalized)
        return path

    @staticmethod
    def wrap(*events: str, calendar_props: tuple[str, ...] = ()) -> str:
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ananta-test//EN"]
        lines.extend(calendar_props)
        for event in events:
            lines.extend(event.strip("\n").split("\n"))
        lines.append("END:VCALENDAR")
        return "\n".join(lines)

    def ics(self, name: str, *events: str, calendar_props: tuple[str, ...] = ()) -> str:
        return self.put(name, self.wrap(*events, calendar_props=calendar_props))

    @staticmethod
    def event(uid: str, *lines: str) -> str:
        return "\n".join(["BEGIN:VEVENT", f"UID:{uid}", *lines, "END:VEVENT"])

    def assert_contract(self, result: dict) -> None:
        self.assertEqual(set(result), {"ok", "events", "partial", "reason"})
        self.assertIsInstance(result["ok"], bool)
        self.assertIsInstance(result["events"], list)
        self.assertIsInstance(result["partial"], bool)
        self.assertIn(result["reason"], REASONS)
        for item in result["events"]:
            self.assertEqual(list(item), EVENT_KEYS)
            self.assertIsInstance(item["id"], str)
            self.assertRegex(item["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertIsInstance(item["title"], str)
            self.assertIsInstance(item["location"], str)
            self.assertRegex(item["start"], r"^(\d{2}:\d{2})?$")
            self.assertRegex(item["end"], r"^(\d{2}:\d{2})?$")
            self.assertIsInstance(item["allDay"], bool)
            self.assertIsInstance(item["continues"], bool)
            self.assertRegex(item["alarm"], r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})?$")
        if not result["ok"]:
            self.assertEqual(result["events"], [])
            self.assertFalse(result["partial"])
            self.assertNotEqual(result["reason"], "")
        if result["partial"]:
            self.assertTrue(result["ok"])
            self.assertNotEqual(result["reason"], "")
        if result["ok"] and not result["partial"]:
            self.assertEqual(result["reason"], "")

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        env = {
            "HOME": "/nonexistent",
            "PATH": os.environ.get("PATH", ""),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        }
        proc = subprocess.run(
            [sys.executable, "-B", SCRIPT, *args],
            cwd=self.dir,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr

    # -- CLI contract ----------------------------------------------------

    def test_cli_emits_one_json_line_and_exit_zero(self) -> None:
        path = self.ics(
            "basic.ics",
            r"""BEGIN:VEVENT
UID:evt-1
DTSTAMP:20260101T000000Z
DTSTART:20260115T150000Z
DTEND:20260115T163000Z
SUMMARY:Planejamento\, fase 1\; sala \\ leste\nLinha 2
LOCATION:Sala 3\, bloco B
BEGIN:VALARM
ACTION:DISPLAY
TRIGGER:-PT15M
DESCRIPTION:Lembrete
END:VALARM
END:VEVENT""",
        )
        code, stdout, stderr = self.run_cli(path, "2026-01-15", "2026-01-15")
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertEqual(len(stdout.splitlines()), 1)
        self.assertTrue(stdout.endswith("\n"))

        result = json.loads(stdout)
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"])
        self.assertEqual(result["reason"], "")
        self.assertEqual(len(result["events"]), 1)
        self.assertEqual(
            result["events"][0],
            {
                "id": "evt-1",
                "date": "2026-01-15",
                "title": "Planejamento, fase 1; sala \\ leste\nLinha 2",
                "location": "Sala 3, bloco B",
                "start": "15:00",
                "end": "16:30",
                "allDay": False,
                "continues": False,
                "alarm": "2026-01-15T14:45",
            },
        )
        self.assertEqual(os.listdir(self.dir), ["basic.ics"])

    def test_cli_errors_exit_one_and_never_echo_content(self) -> None:
        bad = self.put(
            "bad.ics",
            "BEGIN:VCALENDAR\n"
            "BEGIN:VEVENT\n"
            "UID:secret-uid\n"
            "SUMMARY:SUPER_SECRET_CONTENT\n"
            "DTSTART:NOT-A-DATE\n"
            "END:VEVENT\n"
            "END:VCALENDAR\n",
        )
        cases = [
            ((), "invalid"),
            (("only-two", "2026-01-01"), "invalid"),
            (("/nonexistent/secret-name.ics", "2026-01-01", "2026-01-01"), "missing"),
            ((bad, "2026-02-30", "2026-03-01"), "invalid"),
            ((bad, "2026-01-01", "2026-04-04"), "limit"),  # 94 inclusive days
            ((bad, "2026-01-01", "2026-01-31"), "invalid"),
        ]
        for args, reason in cases:
            with self.subTest(args=args):
                code, stdout, stderr = self.run_cli(*args)
                self.assertEqual(code, 1)
                self.assertEqual(stderr, "")
                self.assertEqual(len(stdout.splitlines()), 1)
                result = json.loads(stdout)
                self.assert_contract(result)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], reason)
                self.assertNotIn("SUPER_SECRET_CONTENT", stdout)
                self.assertNotIn("secret-uid", stdout)
                self.assertNotIn("secret-name", stdout)
        code, stdout, stderr = self.run_cli(bad, "2026-01-01", "2026-01-31")
        self.assertEqual(code, 1)
        self.assertEqual(stderr, "")
        self.assertNotIn("SUPER_SECRET_CONTENT", stdout)

    # -- all-day, multi-day, timezone and alarms ------------------------

    def test_all_day_multi_day_and_cross_midnight(self) -> None:
        path = self.ics(
            "span.ics",
            self.event(
                "single-day",
                "DTSTART;VALUE=DATE:20260110",
                "DTEND;VALUE=DATE:20260111",
                "SUMMARY:Um dia",
            ),
            self.event(
                "three-days",
                "DTSTART;VALUE=DATE:20260110",
                "DTEND;VALUE=DATE:20260113",
                "SUMMARY:Feira",
            ),
            self.event(
                "default-day",
                "DTSTART;VALUE=DATE:20260110",
                "SUMMARY:Sem DTEND",
            ),
            self.event(
                "duration-days",
                "DTSTART;VALUE=DATE:20260110",
                "DURATION:P2D",
                "SUMMARY:Dois dias",
            ),
            self.event(
                "night",
                "DTSTART:20260110T230000",
                "DTEND:20260111T013000",
                "SUMMARY:Virada",
            ),
            self.event(
                "midnight",
                "DTSTART:20260110T230000",
                "DURATION:PT1H",
                "SUMMARY:Meia-noite",
            ),
            self.event("point", "DTSTART:20260110T100000", "SUMMARY:Ponto"),
        )
        result = ce.read_calendar(path, "2026-01-10", "2026-01-10")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"])
        events = {item["id"]: item for item in result["events"]}
        self.assertEqual(
            set(events),
            {
                "single-day", "three-days", "default-day", "duration-days",
                "night", "midnight", "point",
            },
        )
        for uid in ("single-day", "default-day"):
            self.assertEqual(events[uid]["date"], "2026-01-10")
            self.assertEqual(events[uid]["start"], "")
            self.assertEqual(events[uid]["end"], "")
            self.assertTrue(events[uid]["allDay"])
            self.assertFalse(events[uid]["continues"])
        for uid in ("three-days", "duration-days"):
            self.assertTrue(events[uid]["allDay"])
            self.assertTrue(events[uid]["continues"])
            self.assertEqual(events[uid]["start"], "")
            self.assertEqual(events[uid]["end"], "")
        self.assertEqual(
            (events["night"]["start"], events["night"]["end"],
             events["night"]["continues"], events["night"]["allDay"]),
            ("23:00", "01:30", True, False),
        )
        self.assertEqual(
            (events["midnight"]["start"], events["midnight"]["end"],
             events["midnight"]["continues"]),
            ("23:00", "00:00", True),
        )
        self.assertEqual(
            (events["point"]["start"], events["point"]["end"],
             events["point"]["continues"]),
            ("10:00", "10:00", False),
        )
        # All-day rows sort before timed rows on the same day.
        self.assertEqual(result["events"][0]["start"], "")
        # An occurrence belongs to its local start date.
        next_day = ce.read_calendar(path, "2026-01-11", "2026-01-11")
        self.assertTrue(next_day["ok"])
        self.assertEqual(next_day["events"], [])

    def test_local_output_shifts_utc_dates_and_display_alarms(self):
        path=self.ics("agenda.ics",
            self.event("early","DTSTART:20261216T013000Z","DTEND:20261216T033000Z","SUMMARY:Early",
                       "BEGIN:VALARM","ACTION:DISPLAY","TRIGGER:-PT30M","END:VALARM"),
            self.event("leave","DTSTART;VALUE=DATE:20261210","DTEND;VALUE=DATE:20261216","SUMMARY:Leave"),
            self.event("next","DTSTART:20261216T044500Z","SUMMARY:Morning"),
            self.event("local","DTSTART:20261215T150000","SUMMARY:Coffee"))
        reply=subprocess.run([sys.executable,"-B",SCRIPT,"--local",path,"2026-12-15","2026-12-15"],
                             env=dict(os.environ,TZ="UTC+3"),capture_output=True,text=True,timeout=4)
        self.assertEqual(reply.returncode,0,reply.stdout)
        items={r["id"]:r for r in json.loads(reply.stdout)["events"]}
        self.assertEqual(set(items),{"leave","early","local"})
        self.assertEqual(items["leave"]["lastDate"],"2026-12-15")
        self.assertEqual(items["local"]["start"],"15:00")
        self.assertEqual(items["early"]["start"],"22:30")
        self.assertEqual(items["early"]["lastDate"],"2026-12-16")
        self.assertEqual(items["early"]["end"],"00:30")
        self.assertEqual(items["early"]["alarm"],"2026-12-15T22:00")

    def test_timezone_utc_floating_and_alarm_selection(self) -> None:
        if not _has_zone("America/New_York"):
            self.skipTest("system tzdata with America/New_York is unavailable")
        path = self.ics(
            "tz.ics",
            self.event(
                "ny",
                'DTSTART;TZID="America/New_York":20260115T090000',
                "DTEND;TZID=America/New_York:20260115T103000",
                "SUMMARY:NY",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER:-PT15M",
                "END:VALARM",
                "BEGIN:VALARM",
                "ACTION:AUDIO",
                "TRIGGER:-PT30M",
                "END:VALARM",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER;VALUE=DATE-TIME:20260115T134000Z",
                "END:VALARM",
            ),
            self.event(
                "utc",
                "DTSTART:20260115T120000Z",
                "DURATION:PT1H",
                "SUMMARY:UTC",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER:-PT10M",
                "END:VALARM",
            ),
            self.event(
                "floating",
                "DTSTART:20260115T183000",
                "DTEND:20260115T190000",
                "SUMMARY:Local",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER:-PT5M",
                "END:VALARM",
            ),
            self.event(
                "end-relative",
                "DTSTART;TZID=America/New_York:20260115T090000",
                "DTEND;TZID=America/New_York:20260115T103000",
                "SUMMARY:Fim",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER;RELATED=END:-PT30M",
                "END:VALARM",
            ),
            self.event(
                "audio-only",
                "DTSTART:20260115T120000Z",
                "DURATION:PT1H",
                "BEGIN:VALARM",
                "ACTION:AUDIO",
                "TRIGGER:-PT10M",
                "END:VALARM",
            ),
            self.event(
                "day-alarm",
                "DTSTART;VALUE=DATE:20260115",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER:-P1D",
                "END:VALARM",
            ),
            self.event(
                "minutes-alarm",
                "DTSTART;VALUE=DATE:20260115",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER:-PT15M",
                "END:VALARM",
            ),
        )
        result = ce.read_calendar(path, "2026-01-15", "2026-01-15")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        events = {item["id"]: item for item in result["events"]}
        self.assertEqual((events["ny"]["start"], events["ny"]["end"]),
                         ("09:00", "10:30"))
        self.assertEqual(events["ny"]["alarm"], "2026-01-15T08:40")
        self.assertEqual((events["utc"]["date"], events["utc"]["start"],
                          events["utc"]["end"], events["utc"]["alarm"]),
                         ("2026-01-15", "12:00", "13:00", "2026-01-15T11:50"))
        self.assertEqual((events["floating"]["start"], events["floating"]["end"],
                          events["floating"]["alarm"]),
                         ("18:30", "19:00", "2026-01-15T18:25"))
        self.assertEqual(events["end-relative"]["alarm"], "2026-01-15T10:00")
        self.assertEqual(events["audio-only"]["alarm"], "")
        self.assertEqual(events["day-alarm"]["alarm"], "2026-01-14T00:00")
        self.assertEqual(events["minutes-alarm"]["alarm"], "2026-01-14T23:45")

    def test_alarm_dst_wall_clock_recurrence(self) -> None:
        if not _has_zone("America/New_York"):
            self.skipTest("system tzdata with America/New_York is unavailable")
        path = self.ics(
            "dst.ics",
            self.event(
                "dst",
                "DTSTART;TZID=America/New_York:20260306T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=DAILY;COUNT=4",
                "SUMMARY:Daily across DST",
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                "TRIGGER:-PT15M",
                "END:VALARM",
            ),
        )
        result = ce.read_calendar(path, "2026-03-06", "2026-03-10")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        got = [(e["date"], e["start"], e["end"], e["alarm"]) for e in result["events"]]
        self.assertEqual(
            got,
            [
                ("2026-03-06", "09:00", "10:00", "2026-03-06T08:45"),
                ("2026-03-07", "09:00", "10:00", "2026-03-07T08:45"),
                ("2026-03-08", "09:00", "10:00", "2026-03-08T08:45"),
                ("2026-03-09", "09:00", "10:00", "2026-03-09T08:45"),
            ],
        )

    # -- recurrence rules ------------------------------------------------

    def test_rrule_daily_count_until_interval_exdate_rdate(self) -> None:
        path = self.ics(
            "rrule.ics",
            self.event(
                "daily",
                "DTSTART:20260101T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=DAILY;COUNT=5",
                "EXDATE:20260103T090000",
                "RDATE:20260110T090000",
                "SUMMARY:Daily",
            ),
            self.event(
                "every2",
                "DTSTART:20260101T100000",
                "DURATION:PT30M",
                "RRULE:FREQ=DAILY;INTERVAL=2;UNTIL=20260107T100000",
            ),
            self.event(
                "before-until",
                "DTSTART:20260110T110000",
                "DURATION:PT30M",
                "RRULE:FREQ=DAILY;UNTIL=20260101T110000",
            ),
            self.event(
                "allday-daily",
                "DTSTART;VALUE=DATE:20260101",
                "RRULE:FREQ=DAILY;COUNT=3",
                "EXDATE;VALUE=DATE:20260102",
                "SUMMARY:Todo dia",
            ),
        )
        result = ce.read_calendar(path, "2026-01-01", "2026-01-12")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        by_uid: dict[str, list[dict]] = {}
        for item in result["events"]:
            by_uid.setdefault(item["id"].split("@", 1)[0], []).append(item)
        daily = by_uid["daily"]
        self.assertEqual(
            [e["date"] for e in daily],
            ["2026-01-01", "2026-01-02", "2026-01-04", "2026-01-05", "2026-01-10"],
        )
        self.assertEqual([e["id"] for e in daily[:2]],
                         ["daily@20260101T090000", "daily@20260102T090000"])
        self.assertTrue(all(e["start"] == "09:00" and e["end"] == "10:00"
                            and e["title"] == "Daily" for e in daily))
        self.assertEqual(
            [e["date"] for e in by_uid["every2"]],
            ["2026-01-01", "2026-01-03", "2026-01-05", "2026-01-07"],
        )
        self.assertNotIn("before-until", by_uid)
        allday = by_uid["allday-daily"]
        self.assertEqual([e["date"] for e in allday], ["2026-01-01", "2026-01-03"])
        self.assertTrue(all(e["allDay"] and e["start"] == "" and e["end"] == ""
                            for e in allday))
        self.assertEqual(allday[0]["id"], "allday-daily@20260101")

        # Inclusive boundaries: only occurrences on Jan 2..Jan 4 are returned.
        clipped = ce.read_calendar(path, "2026-01-02", "2026-01-04")
        self.assert_contract(clipped)
        self.assertEqual(
            [e["date"] for e in clipped["events"] if e["id"].startswith("daily@")],
            ["2026-01-02", "2026-01-04"],
        )

    def test_rrule_weekly_monthly_yearly_byday(self) -> None:
        path = self.ics(
            "byday.ics",
            self.event(
                "weekly",
                "DTSTART:20260105T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE;COUNT=4",
            ),
            self.event(
                "monthly31",
                "DTSTART:20260131T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=MONTHLY;COUNT=4",
            ),
            self.event(
                "monthly-byday",
                "DTSTART:20260101T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=MONTHLY;BYDAY=2TU,-1FR;COUNT=4",
            ),
            self.event(
                "yearly-leap",
                "DTSTART;VALUE=DATE:20240229",
                "RRULE:FREQ=YEARLY;COUNT=3",
            ),
            self.event(
                "yearly-first-monday",
                "DTSTART:20260101T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=YEARLY;BYDAY=1MO;COUNT=3",
            ),
            self.event(
                "yearly-all-mondays",
                "DTSTART:20200101T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=YEARLY;BYDAY=MO",
            ),
        )
        result = ce.read_calendar(path, "2026-01-01", "2026-03-31")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        by_uid: dict[str, list[str]] = {}
        for item in result["events"]:
            by_uid.setdefault(item["id"].split("@", 1)[0], []).append(item["date"])
        self.assertEqual(
            by_uid["weekly"],
            ["2026-01-05", "2026-01-07", "2026-01-19", "2026-01-21"],
        )
        self.assertEqual(by_uid["monthly31"], ["2026-01-31", "2026-03-31"])
        self.assertEqual(
            by_uid["monthly-byday"],
            ["2026-01-01", "2026-01-13", "2026-01-30", "2026-02-10"],
        )
        self.assertNotIn("yearly-leap", by_uid)

        leap = ce.read_calendar(path, "2028-02-28", "2028-03-01")
        self.assertTrue(leap["ok"])
        self.assertEqual(
            [(e["id"], e["date"]) for e in leap["events"]
             if e["id"].startswith("yearly-leap@")],
            [("yearly-leap@20280229", "2028-02-29")],
        )
        first_monday = ce.read_calendar(path, "2027-01-01", "2027-01-10")
        self.assertTrue(first_monday["ok"])
        self.assertEqual(
            [e["date"] for e in first_monday["events"]
             if e["id"].startswith("yearly-first-monday@")],
            ["2027-01-04"],
        )
        mondays = ce.read_calendar(path, "2026-01-01", "2026-01-07")
        self.assertTrue(mondays["ok"])
        self.assertEqual(
            [e["date"] for e in mondays["events"]
             if e["id"].startswith("yearly-all-mondays@")],
            ["2026-01-05"],
        )

    def test_recurrence_exceptions_moves_and_cancellations(self) -> None:
        path = self.ics(
            "exceptions.ics",
            self.event(
                "series",
                "DTSTART:20260101T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=DAILY;COUNT=5",
                "SUMMARY:Original",
            ),
            self.event(
                "series",
                "RECURRENCE-ID:20260103T090000",
                "DTSTART:20260103T110000",
                "DURATION:PT2H",
                "SUMMARY:Moved",
                "LOCATION:Outra sala",
            ),
            self.event(
                "series",
                "RECURRENCE-ID:20260104T090000",
                "DTSTART:20260104T090000",
                "STATUS:CANCELLED",
            ),
            self.event(
                "moves",
                "DTSTART:20260101T080000",
                "DURATION:PT1H",
                "RRULE:FREQ=DAILY;COUNT=5",
                "SUMMARY:Move out",
            ),
            self.event(
                "moves",
                "RECURRENCE-ID:20260105T080000",
                "DTSTART:20260106T070000",
                "DURATION:PT30M",
                "SUMMARY:Moved next day",
            ),
            self.event("cancelled-single", "DTSTART:20260102T100000", "STATUS:CANCELLED"),
        )
        result = ce.read_calendar(path, "2026-01-01", "2026-01-07")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        series = [(e["id"], e["date"], e["start"], e["end"], e["title"])
                  for e in result["events"] if e["id"].startswith("series@")]
        self.assertEqual(
            series,
            [
                ("series@20260101T090000", "2026-01-01", "09:00", "10:00", "Original"),
                ("series@20260102T090000", "2026-01-02", "09:00", "10:00", "Original"),
                ("series@20260103T090000", "2026-01-03", "11:00", "13:00", "Moved"),
                ("series@20260105T090000", "2026-01-05", "09:00", "10:00", "Original"),
            ],
        )
        moved_row = next(e for e in result["events"]
                         if e["id"] == "series@20260103T090000")
        self.assertEqual(moved_row["location"], "Outra sala")
        moves = [(e["id"], e["date"], e["start"], e["end"], e["title"])
                 for e in result["events"] if e["id"].startswith("moves@")]
        self.assertEqual(
            moves,
            [
                ("moves@20260101T080000", "2026-01-01", "08:00", "09:00", "Move out"),
                ("moves@20260102T080000", "2026-01-02", "08:00", "09:00", "Move out"),
                ("moves@20260103T080000", "2026-01-03", "08:00", "09:00", "Move out"),
                ("moves@20260104T080000", "2026-01-04", "08:00", "09:00", "Move out"),
                ("moves@20260105T080000", "2026-01-06", "07:00", "07:30", "Moved next day"),
            ],
        )
        self.assertFalse(any(e["id"].startswith("cancelled-single") for e in result["events"]))

        # Querying Jan 5 alone must not resurrect the moved occurrence.
        only_fifth = ce.read_calendar(path, "2026-01-05", "2026-01-05")
        self.assertTrue(only_fifth["ok"])
        self.assertEqual(
            [(e["id"], e["date"]) for e in only_fifth["events"]],
            [("series@20260105T090000", "2026-01-05")],
        )
        only_sixth = ce.read_calendar(path, "2026-01-06", "2026-01-06")
        self.assertTrue(only_sixth["ok"])
        self.assertEqual(
            [(e["id"], e["date"]) for e in only_sixth["events"]],
            [("moves@20260105T080000", "2026-01-06")],
        )

    def test_cancelled_master_method_cancel_and_only_cancelled(self) -> None:
        mixed = self.ics(
            "mixed.ics",
            self.event(
                "mix",
                "DTSTART:20260101T090000",
                "DURATION:PT1H",
                "RRULE:FREQ=DAILY;COUNT=3",
                "STATUS:CANCELLED",
            ),
            self.event(
                "mix",
                "RECURRENCE-ID:20260102T090000",
                "DTSTART:20260102T100000",
                "DURATION:PT1H",
                "SUMMARY:Active override",
            ),
        )
        result = ce.read_calendar(mixed, "2026-01-01", "2026-01-05")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        self.assertEqual(
            [(e["id"], e["date"], e["start"], e["title"]) for e in result["events"]],
            [("mix@20260102T090000", "2026-01-02", "10:00", "Active override")],
        )

        method = self.ics(
            "method.ics",
            self.event("m", "DTSTART:20260101T090000", "DURATION:PT1H"),
            calendar_props=("METHOD:CANCEL",),
        )
        cancelled = ce.read_calendar(method, "2026-01-01", "2026-01-05")
        self.assertTrue(cancelled["ok"])
        self.assertFalse(cancelled["partial"])
        self.assertEqual(cancelled["events"], [])

        only_cancelled = self.ics(
            "only-cancel.ics",
            self.event("c", "DTSTART:20260101T090000", "STATUS:CANCELLED"),
        )
        empty = ce.read_calendar(only_cancelled, "2026-01-01", "2026-01-05")
        self.assert_contract(empty)
        self.assertTrue(empty["ok"])
        self.assertFalse(empty["partial"])
        self.assertEqual(empty["events"], [])

    # -- dedupe, directory behavior and parsing details ------------------

    def test_uid_dedupe_prefers_higher_sequence(self) -> None:
        sub = os.path.join(self.dir, "dir")
        os.makedirs(sub)
        self.put(
            "dir/a.ics",
            self.wrap(
                self.event(
                    "shared", "SEQUENCE:1", "DTSTART:20260110T090000",
                    "DURATION:PT1H", "SUMMARY:Old",
                )
            ),
        )
        self.put(
            "dir/b.ICS",
            self.wrap(
                self.event(
                    "shared", "SEQUENCE:2", "DTSTART:20260111T090000",
                    "DURATION:PT1H", "SUMMARY:New",
                ),
                self.event(
                    "shared-2", "SEQUENCE:1", "DTSTART:20260112T090000",
                    "DURATION:PT1H", "SUMMARY:Other",
                ),
            ),
        )
        result = ce.read_calendar(sub, "2026-01-10", "2026-01-12")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        self.assertEqual(
            [(e["id"], e["date"], e["title"]) for e in result["events"]],
            [("shared", "2026-01-11", "New"), ("shared-2", "2026-01-12", "Other")],
        )

        # With equal SEQUENCE, the later duplicate in file order wins.
        equal = self.ics(
            "equal.ics",
            self.event("dup", "SEQUENCE:1", "DTSTART:20260110T090000",
                       "DURATION:PT1H", "SUMMARY:First"),
            self.event("dup", "SEQUENCE:1", "DTSTART:20260111T090000",
                       "DURATION:PT1H", "SUMMARY:Second"),
        )
        equal_result = ce.read_calendar(equal, "2026-01-10", "2026-01-12")
        self.assertTrue(equal_result["ok"])
        self.assertEqual(
            [(e["date"], e["title"]) for e in equal_result["events"]],
            [("2026-01-11", "Second")],
        )

    def test_directory_one_level_and_partial_invalid(self) -> None:
        sub = os.path.join(self.dir, "cal")
        os.makedirs(os.path.join(sub, "nested"))
        os.makedirs(os.path.join(sub, "folder.ics"))
        good = self.wrap(self.event("a", "DTSTART;VALUE=DATE:20260110", "SUMMARY:A"))
        self.put("cal/a.ics", good)
        self.put("cal/b.ICAL", self.wrap(
            self.event("b", "DTSTART;VALUE=DATE:20260111", "SUMMARY:B")
        ))
        self.put("cal/ignore.txt", self.wrap(
            self.event("ignored", "DTSTART;VALUE=DATE:20260110", "SUMMARY:Ignored")
        ))
        self.put("cal/nested/c.ics", self.wrap(
            self.event("nested", "DTSTART;VALUE=DATE:20260110", "SUMMARY:Nested")
        ))
        self.put("cal/folder.ics/d.ics", self.wrap(
            self.event("inside-folder", "DTSTART;VALUE=DATE:20260110")
        ))

        clean = ce.read_calendar(sub, "2026-01-10", "2026-01-11")
        self.assert_contract(clean)
        self.assertTrue(clean["ok"])
        self.assertFalse(clean["partial"], clean)
        self.assertEqual([e["id"] for e in clean["events"]], ["a", "b"])

        self.put("cal/zz-bad.ics", "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:x\nEND:VCALENDAR\n")
        partial = ce.read_calendar(sub, "2026-01-10", "2026-01-11")
        self.assert_contract(partial)
        self.assertTrue(partial["ok"])
        self.assertTrue(partial["partial"])
        self.assertEqual(partial["reason"], "invalid")
        self.assertEqual([e["id"] for e in partial["events"]], ["a", "b"])

        self.put("cal/zz-bad-utf8.ics", b"BEGIN:VCALENDAR\nSUMMARY:\xff\xfe\nEND:VCALENDAR\n")
        partial_utf8 = ce.read_calendar(sub, "2026-01-10", "2026-01-11")
        self.assertTrue(partial_utf8["ok"])
        self.assertTrue(partial_utf8["partial"])
        self.assertEqual(partial_utf8["reason"], "invalid")

        # A directory with no matching files is a valid empty agenda.
        empty_dir = os.path.join(self.dir, "empty")
        os.makedirs(empty_dir)
        self.put("empty/readme.txt", "not a calendar")
        empty = ce.read_calendar(empty_dir, "2026-01-10", "2026-01-11")
        self.assert_contract(empty)
        self.assertTrue(empty["ok"])
        self.assertFalse(empty["partial"])
        self.assertEqual(empty["events"], [])

    def test_path_safety_relative_symlink_special_and_missing(self) -> None:
        good = self.wrap(self.event("ok", "DTSTART;VALUE=DATE:20260110", "SUMMARY:OK"))
        file_path = self.put("files/good.ics", good)
        self.put("files/note.txt", good)
        link_dir = os.path.join(self.dir, "links")
        os.makedirs(link_dir)
        file_link = os.path.join(link_dir, "link.ics")
        os.symlink(file_path, file_link)
        parent_link = os.path.join(self.dir, "parent-link")
        os.symlink(os.path.join(self.dir, "files"), parent_link)
        fifo_path = os.path.join(link_dir, "pipe.ics")
        os.mkfifo(fifo_path)
        fifo_txt = os.path.join(link_dir, "pipe.txt")
        os.mkfifo(fifo_txt)

        def check(path: str, ok: bool, partial: bool, reason: str) -> dict:
            result = ce.read_calendar(path, "2026-01-10", "2026-01-10")
            self.assert_contract(result)
            self.assertEqual((result["ok"], result["partial"], result["reason"]),
                             (ok, partial, reason))
            return result

        check("relative/good.ics", False, False, "invalid")
        # Kernel resolution of "link/.." can escape lexical normalization;
        # dot-dot components are refused outright.
        dotted = os.path.join(self.dir, "files", "..", "files", "good.ics")
        check(dotted, False, False, "invalid")
        check(os.path.join(self.dir, ".", "files", "good.ics"), True, False, "")
        check(os.path.join(self.dir, "does-not-exist.ics"), False, False, "missing")
        check(os.path.join(self.dir, "files/note.txt"), False, False, "unsupported")
        check(file_link, False, False, "invalid")
        check(os.path.join(parent_link, "good.ics"), False, False, "invalid")
        check(fifo_path, False, False, "invalid")
        check(os.path.join(link_dir, "missing.ics"), False, False, "missing")

        # Non-matching special entries are ignored; matching symlinks and
        # special files are refused, while valid neighbours remain usable.
        only_special = ce.read_calendar(link_dir, "2026-01-10", "2026-01-10")
        self.assert_contract(only_special)
        self.assertFalse(only_special["ok"])
        self.assertEqual(only_special["reason"], "invalid")

        self.put("links/good.ics", good)
        mixed = ce.read_calendar(link_dir, "2026-01-10", "2026-01-10")
        self.assert_contract(mixed)
        self.assertTrue(mixed["ok"])
        self.assertTrue(mixed["partial"])
        self.assertEqual(mixed["reason"], "invalid")
        self.assertEqual([e["id"] for e in mixed["events"]], ["ok"])

    def test_permission_error_when_enforced(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root ignores chmod permission bits")
        blocked = self.put(
            "blocked.ics",
            self.wrap(self.event("x", "DTSTART;VALUE=DATE:20260110")),
        )
        os.chmod(blocked, 0)
        result = ce.read_calendar(blocked, "2026-01-10", "2026-01-10")
        self.assert_contract(result)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "permission")

    def test_escaping_folding_utf8_bom_and_lf(self) -> None:
        text = (
            "\ufeffBEGIN:VCALENDAR\n"
            "VERSION:2.0\n"
            "BEGIN:VEVENT\n"
            "UID:esc\n"
            "DTSTART;VALUE=DATE:20260110\n"
            "SUMMARY:Reunião 🚀\\, parte 1\\; muito\n"
            "  longa\\nlinha 2\\\\fim\n"
            "LOCATION:Sala\\, prédio A\\; andar\n"
            "\t3\n"
            "END:VEVENT\n"
            "END:VCALENDAR\n"
        )
        path = self.put("esc.ics", text.encode("utf-8"), crlf=False)
        result = ce.read_calendar(path, "2026-01-10", "2026-01-10")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertFalse(result["partial"], result)
        self.assertEqual(len(result["events"]), 1)
        event = result["events"][0]
        self.assertEqual(event["title"], "Reunião 🚀, parte 1; muito longa\nlinha 2\\fim")
        self.assertEqual(event["location"], "Sala, prédio A; andar3")
        self.assertEqual(event["id"], "esc")

    # -- unsupported/invalid events and partial results ------------------

    def test_unsupported_events_and_partial_reasons(self) -> None:
        valid = self.event("valid", "DTSTART;VALUE=DATE:20260110", "SUMMARY:Valid")
        hourly = self.event(
            "hourly", "DTSTART:20260110T090000", "DURATION:PT1H",
            "RRULE:FREQ=HOURLY;COUNT=3",
        )
        bymonthday = self.event(
            "bymonthday", "DTSTART:20260110T090000", "DURATION:PT1H",
            "RRULE:FREQ=MONTHLY;BYMONTHDAY=10;COUNT=2",
        )
        unknown_tz = self.event(
            "unknown-tz", "DTSTART;TZID=Mars/Olympus:20260110T090000",
            "DURATION:PT1H",
        )
        path = self.ics("unsupported.ics", valid, hourly)
        result = ce.read_calendar(path, "2026-01-10", "2026-01-10")
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertTrue(result["partial"])
        self.assertEqual(result["reason"], "unsupported")
        self.assertEqual([e["id"] for e in result["events"]], ["valid"])

        only_unsupported = self.ics("only-unsupported.ics", bymonthday)
        hard = ce.read_calendar(only_unsupported, "2026-01-10", "2026-01-10")
        self.assert_contract(hard)
        self.assertFalse(hard["ok"])
        self.assertEqual(hard["reason"], "unsupported")

        tz_partial = self.ics("tz-unsupported.ics", valid, unknown_tz)
        tz_result = ce.read_calendar(tz_partial, "2026-01-10", "2026-01-10")
        self.assertTrue(tz_result["ok"])
        self.assertTrue(tz_result["partial"])
        self.assertEqual(tz_result["reason"], "unsupported")
        self.assertEqual([e["id"] for e in tz_result["events"]], ["valid"])

        bad_dt = self.event("bad-dt", "DTSTART:20260230T090000", "SUMMARY:Bad")
        invalid_partial = self.ics("invalid-partial.ics", valid, bad_dt)
        invalid_result = ce.read_calendar(invalid_partial, "2026-01-10", "2026-01-10")
        self.assertTrue(invalid_result["ok"])
        self.assertTrue(invalid_result["partial"])
        self.assertEqual(invalid_result["reason"], "invalid")
        self.assertEqual([e["id"] for e in invalid_result["events"]], ["valid"])

        no_uid = "\n".join([
            "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20260110", "END:VEVENT",
        ])
        only_invalid = self.ics("only-invalid.ics", no_uid)
        hard_invalid = ce.read_calendar(only_invalid, "2026-01-10", "2026-01-10")
        self.assertFalse(hard_invalid["ok"])
        self.assertEqual(hard_invalid["reason"], "invalid")

        ranged = self.ics(
            "range-override.ics",
            self.event(
                "range", "DTSTART:20260110T090000", "DURATION:PT1H",
                "RRULE:FREQ=DAILY;COUNT=2", "SUMMARY:Master",
            ),
            self.event(
                "range", "RECURRENCE-ID;RANGE=THISANDFUTURE:20260110T090000",
                "DTSTART:20260110T100000", "DURATION:PT1H",
                "SUMMARY:Unsupported range",
            ),
        )
        ranged_result = ce.read_calendar(ranged, "2026-01-10", "2026-01-11")
        self.assertTrue(ranged_result["ok"])
        self.assertTrue(ranged_result["partial"])
        self.assertEqual(ranged_result["reason"], "unsupported")
        self.assertEqual(
            [(e["date"], e["title"]) for e in ranged_result["events"]],
            [("2026-01-10", "Master"), ("2026-01-11", "Master")],
        )

    # -- dates, ranges and limits ---------------------------------------

    def test_range_validation_and_93_day_inclusive_limit(self) -> None:
        path = self.ics(
            "range.ics",
            self.event("d", "DTSTART:20260101T090000", "DURATION:PT1H",
                       "RRULE:FREQ=DAILY"),
        )
        ninety_three = ce.read_calendar(path, "2026-01-01", "2026-04-03")
        self.assert_contract(ninety_three)
        self.assertTrue(ninety_three["ok"])
        self.assertFalse(ninety_three["partial"], ninety_three)
        self.assertEqual(len(ninety_three["events"]), 93)
        self.assertEqual(ninety_three["events"][0]["date"], "2026-01-01")
        self.assertEqual(ninety_three["events"][-1]["date"], "2026-04-03")

        ninety_four = ce.read_calendar(path, "2026-01-01", "2026-04-04")
        self.assert_contract(ninety_four)
        self.assertFalse(ninety_four["ok"])
        self.assertEqual(ninety_four["reason"], "limit")

        backwards = ce.read_calendar(path, "2026-01-10", "2026-01-09")
        self.assertEqual((backwards["ok"], backwards["reason"]), (False, "invalid"))
        bad = ce.read_calendar(path, "2026-1-1", "2026-01-09")
        self.assertEqual((bad["ok"], bad["reason"]), (False, "invalid"))
        bad_leap = ce.read_calendar(path, "2026-02-29", "2026-03-01")
        self.assertEqual((bad_leap["ok"], bad_leap["reason"]), (False, "invalid"))
        self.assertTrue(ce.read_calendar(path, date(2026, 1, 1), date(2026, 1, 2))["ok"])

    def test_size_item_and_cost_limits(self) -> None:
        base_limits = ce.DEFAULT_LIMITS
        daily = self.ics(
            "daily.ics",
            self.event("d", "DTSTART:20260101T090000", "DURATION:PT1H",
                       "RRULE:FREQ=DAILY;COUNT=20", "SUMMARY:Daily"),
        )
        # Per-file byte limit on a direct file.
        tiny = replace(base_limits, max_file_bytes=80)
        over = ce.read_calendar(daily, "2026-01-01", "2026-01-31", tiny)
        self.assert_contract(over)
        self.assertFalse(over["ok"])
        self.assertEqual(over["reason"], "limit")

        # Global event limit truncates output and marks partial.
        max_events = replace(base_limits, max_events=5)
        capped = ce.read_calendar(daily, "2026-01-01", "2026-01-31", max_events)
        self.assert_contract(capped)
        self.assertTrue(capped["ok"])
        self.assertTrue(capped["partial"])
        self.assertEqual(capped["reason"], "limit")
        self.assertEqual(len(capped["events"]), 5)

        # Per-event occurrence limit.
        per_event = replace(base_limits, max_occurrences_per_event=3)
        occ = ce.read_calendar(daily, "2026-01-01", "2026-01-31", per_event)
        self.assertTrue(occ["ok"])
        self.assertTrue(occ["partial"])
        self.assertEqual(occ["reason"], "limit")
        self.assertEqual(len(occ["events"]), 3)

        # RRULE step budget marks partial even with COUNT in the far past.
        steps = replace(base_limits, max_rrule_steps_per_event=3)
        step_result = ce.read_calendar(daily, "2026-01-01", "2026-01-31", steps)
        self.assertTrue(step_result["ok"])
        self.assertTrue(step_result["partial"])
        self.assertEqual(step_result["reason"], "limit")
        self.assertEqual([e["date"] for e in step_result["events"]],
                         ["2026-01-01", "2026-01-02"])

        # Per-file VEVENT cap keeps the first events and flags partial.
        three = self.ics(
            "three.ics",
            self.event("a", "DTSTART;VALUE=DATE:20260110"),
            self.event("b", "DTSTART;VALUE=DATE:20260111"),
            self.event("c", "DTSTART;VALUE=DATE:20260112"),
        )
        vevents = replace(base_limits, max_vevents_per_file=2)
        truncated = ce.read_calendar(three, "2026-01-10", "2026-01-12", vevents)
        self.assertTrue(truncated["ok"])
        self.assertTrue(truncated["partial"])
        self.assertEqual(truncated["reason"], "limit")
        self.assertEqual([e["id"] for e in truncated["events"]], ["a", "b"])

        # Text limit truncates safely and marks partial.
        long_title = self.ics(
            "long.ics",
            self.event("long", "DTSTART;VALUE=DATE:20260110",
                       "SUMMARY:abcdefghij"),
        )
        text_limits = replace(base_limits, max_text_chars=5)
        clipped = ce.read_calendar(long_title, "2026-01-10", "2026-01-10", text_limits)
        self.assertTrue(clipped["ok"])
        self.assertTrue(clipped["partial"])
        self.assertEqual(clipped["reason"], "limit")
        self.assertEqual(clipped["events"][0]["title"], "abcde")

        # Display-alarm cap.
        alarms = self.ics(
            "alarms.ics",
            self.event(
                "many-alarms", "DTSTART:20260110T090000", "DURATION:PT1H",
                "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT5M", "END:VALARM",
                "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT10M", "END:VALARM",
            ),
        )
        alarm_limits = replace(base_limits, max_alarms_per_event=1)
        alarm_result = ce.read_calendar(alarms, "2026-01-10", "2026-01-10", alarm_limits)
        self.assertTrue(alarm_result["ok"])
        self.assertTrue(alarm_result["partial"])
        self.assertEqual(alarm_result["reason"], "limit")
        self.assertEqual(alarm_result["events"][0]["alarm"], "2026-01-10T08:55")

    def test_directory_file_count_total_size_and_partial_limits(self) -> None:
        base_limits = ce.DEFAULT_LIMITS
        sub = os.path.join(self.dir, "limited")
        os.makedirs(sub)
        for name, uid in (("a.ics", "a"), ("b.ics", "b"), ("c.ics", "c")):
            self.put(
                os.path.join("limited", name),
                self.wrap(self.event(uid, "DTSTART;VALUE=DATE:20260110",
                                     "SUMMARY:" + "x" * 40)),
            )

        one_file = replace(base_limits, max_files=1)
        result = ce.read_calendar(sub, "2026-01-10", "2026-01-10", one_file)
        self.assert_contract(result)
        self.assertTrue(result["ok"])
        self.assertTrue(result["partial"])
        self.assertEqual(result["reason"], "limit")
        self.assertEqual([e["id"] for e in result["events"]], ["a"])

        first_size = os.path.getsize(os.path.join(sub, "a.ics"))
        two_events = replace(base_limits, max_total_bytes=first_size + 1)
        total = ce.read_calendar(sub, "2026-01-10", "2026-01-10", two_events)
        self.assert_contract(total)
        self.assertTrue(total["ok"])
        self.assertTrue(total["partial"])
        self.assertEqual(total["reason"], "limit")
        self.assertEqual([e["id"] for e in total["events"]], ["a"])

        small = replace(base_limits, max_file_bytes=100)
        over = ce.read_calendar(sub, "2026-01-10", "2026-01-10", small)
        self.assertFalse(over["ok"])
        self.assertEqual(over["reason"], "limit")


if __name__ == "__main__":
    unittest.main()
