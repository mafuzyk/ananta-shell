"""Mocked contract tests for forge_activity.py and static ForgeTile checks.

No real network, session sockets, display, subprocesses or disk writes: every
transport is scripted or mocked. Run only with:
    env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
        python3 -B tests/test_forge_activity.py
"""
import io
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import forge_activity as app  # noqa: E402


JAY_ENV = {
    "JAY_SHELL_SESSION": "1",
    "ANANTA_SESSION_BACKEND": "jay",
    "ANANTA_SESSION_ROLE": "managed",
    "ANANTA_SESSION_PID": "4242",
    "HOME": "/nonexistent",
    "XDG_RUNTIME_DIR": "/nonexistent",
    "WAYLAND_DISPLAY": "wayland-9",
}
HYPR_ENV = {
    "ANANTA_DESKTOP": "1",
    "ANANTA_SESSION_BACKEND": "hyprland",
    "ANANTA_SESSION_ROLE": "attached",
    "ANANTA_SESSION_PID": "4242",
    "HYPRLAND_INSTANCE_SIGNATURE": "synthetic",
    "HOME": "/nonexistent",
    "XDG_RUNTIME_DIR": "/nonexistent",
    "WAYLAND_DISPLAY": "wayland-9",
}
JAY_REPORT = {
    "version": 1, "identityValid": True, "backend": "jay",
    "role": "managed", "reason": "",
}
HYPR_REPORT = {
    "version": 1, "identityValid": True, "backend": "hyprland",
    "role": "attached", "reason": "",
}
SECRET = "SECRET-REPO-TITLE-TOKEN"


def encode(value) -> bytes:
    return json.dumps(value).encode("utf-8")


def event(stamp="2026-12-15T12:00:00Z", *, public=True, **extra):
    item = {
        "id": "1",
        "type": "PushEvent",
        "actor": {"login": "someone", "display_login": SECRET},
        "repo": {"id": 7, "name": SECRET + "/private-name", "url": "https://example.invalid"},
        "payload": {"commits": [{"message": SECRET}], "ref": "refs/heads/" + SECRET},
        "created_at": stamp,
    }
    if public is not None:
        item["public"] = public
    item.update(extra)
    return item


def events(*stamps, **kwargs):
    return [event(stamp, **kwargs) for stamp in stamps]


def ok_days(days, partial=False):
    total = sum(item["count"] for item in days)
    return {"ok": True, "reason": "", "days": days, "total": total, "partial": partial}


class FakeFetcher:
    """Strict scripted fetcher: unexpected calls or extra calls fail the test."""

    def __init__(self, outcomes=()):
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, account):
        self.calls.append(account)
        if not self.outcomes:
            raise AssertionError("unexpected fetch")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        if callable(outcome) and not isinstance(outcome, (bytes, bytearray, str)):
            return outcome(account)
        return outcome


_MISSING = object()


def run_activity(account="octocat", *, env=JAY_ENV, report=_MISSING, outcomes=()):
    fetcher = FakeFetcher(outcomes)
    expected = (HYPR_REPORT if env is HYPR_ENV else JAY_REPORT) if report is _MISSING else report
    with patch.object(app.session_identity, "identify",
                      return_value=expected) as identify:
        result = app.activity(account, env, fetcher=fetcher)
    return result, fetcher, identify


# ---------------------------------------------------------------------------
# Result contract and validation.
# ---------------------------------------------------------------------------

class ContractTests(unittest.TestCase):
    def test_result_shape_and_fixed_reason_vocabulary(self):
        failure = app._failure("timeout")
        self.assertEqual(list(failure), ["ok", "reason", "days", "total", "partial"])
        self.assertIs(failure["ok"], False)
        self.assertEqual(failure["reason"], "timeout")
        self.assertEqual(failure["days"], [])
        self.assertEqual(failure["total"], 0)
        self.assertIs(failure["partial"], False)
        for bogus in ("", None, 7, "bogus", "ok", []):
            self.assertEqual(app._failure(bogus)["reason"], "error")
        for reason in app.REASONS:
            if reason:
                self.assertEqual(app._failure(reason)["reason"], reason)
        self.assertEqual(app.REASONS, frozenset((
            "", "usage", "invalid", "blocked", "unverified", "timeout",
            "http", "redirect", "limit", "protocol", "unavailable", "error")))

        success = app._success(
            [{"date": "2026-12-15", "count": 2}, {"date": "2026-12-14", "count": 1}],
            3, True)
        self.assertEqual(list(success), ["ok", "reason", "days", "total", "partial"])
        self.assertIs(success["ok"], True)
        self.assertEqual(success["reason"], "")
        self.assertEqual(success["days"], [
            {"date": "2026-12-14", "count": 1},
            {"date": "2026-12-15", "count": 2},
        ])
        self.assertEqual(success["total"], 3)
        self.assertIs(success["partial"], True)
        # Junk entries are dropped, partial is coerced strictly.
        cleaned = app._success([None, {"date": 1, "count": 1},
                                {"date": "2026-12-14", "count": "2"},
                                {"date": "2026-12-14", "count": -1},
                                {"date": "2026-12-14", "count": 4}], 4, 1)
        self.assertEqual(cleaned["days"], [{"date": "2026-12-14", "count": 4}])
        self.assertIs(cleaned["partial"], False)

    def test_limits_and_fixed_endpoint_constants(self):
        self.assertEqual(app.MAX_EVENTS, 100)
        self.assertEqual(app.API_HOST, "api.github.com")
        self.assertEqual(app.API_PORT, 443)
        self.assertEqual(
            app.API_URL.format(account="octocat"),
            "https://api.github.com/users/octocat/events/public?per_page=100")
        self.assertEqual(
            app.API_TARGET.format(account="octocat"),
            "/users/octocat/events/public?per_page=100")
        self.assertLessEqual(app.REQUEST_TIMEOUT, 5.0)
        self.assertGreater(app.REQUEST_TIMEOUT, 0)
        self.assertLessEqual(app.MAX_RESPONSE_BYTES, 4 * 1024 * 1024)
        self.assertGreaterEqual(app.MAX_RESPONSE_BYTES, 256 * 1024)
        self.assertLessEqual(app.MAX_INPUT_BYTES, 8192)


class AccountValidationTests(unittest.TestCase):
    def test_valid_public_names(self):
        valid = ["a", "A", "0", "octocat", "a-b", "a1-B2-c3", "a" * 39,
                 "a" * 29 + "-b" * 5]
        self.assertEqual(len("a" * 29 + "-b" * 5), 39)
        for account in valid:
            with self.subTest(account=account):
                self.assertTrue(app.valid_account(account))

    def test_invalid_public_names(self):
        invalid = [
            "", "a" * 40, "-a", "a-", "a--b", "a---b", "--", "-", "a_b",
            "a.b", "a b", " a", "a ", "a\tb", "josé", "ａ", "a/b", "a?b",
            "a#b", "a\n", "..", "../x", "a\\b", "a:b", "a@b", "a+b",
            "%61", "a" * 39 + "-", None, True, 0, 1, [], {}, b"octocat",
        ]
        for account in invalid:
            with self.subTest(account=account):
                self.assertFalse(app.valid_account(account))

    def test_bad_account_is_invalid_before_gate_or_fetch(self):
        fetcher = FakeFetcher()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify:
            for account in ("", "-bad", "bad-", "bad--name", "bad_name",
                            "a" * 40, "josé", "a/b?x=1"):
                with self.subTest(account=account):
                    self.assertEqual(app.activity(account, JAY_ENV, fetcher=fetcher),
                                     app._failure("invalid"))
                    raw = encode({"account": account}) + b"\n"
                    self.assertEqual(app.execute(raw, JAY_ENV, fetcher=fetcher),
                                     app._failure("invalid"))
        identify.assert_not_called()
        self.assertEqual(fetcher.calls, [])


class RequestParsingTests(unittest.TestCase):
    def test_accepts_one_json_line_with_optional_single_newline(self):
        fetcher = FakeFetcher([encode([])] * 6)
        with patch.object(app.session_identity, "identify",
                          return_value=JAY_REPORT) as identify:
            for raw in (b'{"account":"octocat"}',
                        b'{"account":"octocat"}\n',
                        b'{"account":"octocat"}\r\n',
                        '{"account":"octocat"}',
                        '{"account":"octocat"}\n',
                        '{"account":"octocat"}\r\n'):
                with self.subTest(raw=raw):
                    result = app.execute(raw, JAY_ENV, fetcher=fetcher)
                    self.assertEqual(result, ok_days([]))
        self.assertEqual(fetcher.calls, ["octocat"] * 6)
        self.assertEqual(identify.call_count, 6)

    def test_malformed_requests_are_usage_without_identify_or_fetch(self):
        cases = [
            b"", b"\n", b"\r\n", b" ", b"{}", b"[]", b'["octocat"]',
            b"null", b"true", b"123", b'"octocat"', b'{"account":1}',
            b'{"account":null}', b'{"account":true}', b'{"account":["a"]}',
            b'{"account":{"name":"a"}}', b'{"account":"a","extra":1}',
            b'{"extra":1,"account":"a"}', b'{"account":"a","account":"b"}',
            b'{"account":"a",}', b'{"account":NaN}', b'{"account":"a"}x',
            b'{"account":"a"}\n{"account":"b"}', b'{"account":"a"}\n\n',
            b'{"account":"a"}\n ', b'{"account":"a"}\r', b'{"account":"a"}\r\r\n',
            b'{"account":"\xff"}', b'{"account":"\xc3"}',
            b'{"account":"' + b"a" * 5000 + b'"}',
            "{" * 2000, None, 42, [], b"", {"account": "a"},
        ]
        fetcher = FakeFetcher()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify:
            for raw in cases:
                with self.subTest(raw=repr(raw)[:60]):
                    self.assertEqual(app.execute(raw, JAY_ENV, fetcher=fetcher),
                                     app._failure("usage"))
            # A lone surrogate cannot be encoded as UTF-8 and must not crash.
            self.assertEqual(app.execute('{"account":"\ud800"}', JAY_ENV,
                                         fetcher=fetcher),
                             app._failure("usage"))
        identify.assert_not_called()
        self.assertEqual(fetcher.calls, [])

    def test_input_size_boundary(self):
        prefix = b'{"account":"'
        suffix = b'"}'
        filler = app.MAX_INPUT_BYTES - len(prefix) - len(suffix)
        exact = prefix + b"a" * filler + suffix
        self.assertEqual(len(exact), app.MAX_INPUT_BYTES)
        # Valid shape but too long account -> invalid (parse accepted).
        self.assertEqual(app.execute(exact, JAY_ENV, fetcher=FakeFetcher()),
                         app._failure("invalid"))
        over = exact[:-1] + b'x"}'
        self.assertGreater(len(over), app.MAX_INPUT_BYTES)
        self.assertEqual(app.execute(over, JAY_ENV, fetcher=FakeFetcher()),
                         app._failure("usage"))
        # A short valid line padded with spaces to the byte limit still parses.
        padded = b'{"account":"octocat"}' + b" " * (app.MAX_INPUT_BYTES - 21)
        self.assertEqual(len(padded), app.MAX_INPUT_BYTES)
        fetcher = FakeFetcher([encode([])])
        with patch.object(app.session_identity, "identify", return_value=JAY_REPORT):
            self.assertEqual(app.execute(padded, JAY_ENV, fetcher=fetcher), ok_days([]))
        self.assertEqual(fetcher.calls, ["octocat"])


# ---------------------------------------------------------------------------
# Session gate before any network access.
# ---------------------------------------------------------------------------

class GateTests(unittest.TestCase):
    def test_preflight_blocks_before_identify_or_fetch(self):
        jay, hypr = JAY_ENV, HYPR_ENV
        hypr_no_desktop = dict(hypr)
        hypr_no_desktop.pop("ANANTA_DESKTOP")
        hypr_no_backend = dict(hypr)
        hypr_no_backend.pop("ANANTA_SESSION_BACKEND")
        jay_no_legacy = dict(jay)
        jay_no_legacy.pop("JAY_SHELL_SESSION")
        cases = [
            {}, {"HOME": "/nonexistent"},
            dict(jay, MAFU_NESTED="1"), dict(jay, MAFU_NESTED=""),
            dict(jay, WAYLAND_SOCKET="7"), dict(jay, WAYLAND_SOCKET=""),
            dict(jay, ANANTA_SESSION_ROLE="editor"),
            dict(jay, ANANTA_SESSION_ROLE="lab"),
            dict(jay, ANANTA_SESSION_ROLE="attached"),
            dict(jay, ANANTA_SESSION_ROLE=""),
            dict(jay, ANANTA_SESSION_BACKEND="hyprland"),
            dict(jay, ANANTA_SESSION_BACKEND="none"),
            dict(jay, ANANTA_SESSION_BACKEND=""),
            jay_no_legacy, dict(jay, JAY_SHELL_SESSION="true"),
            dict(jay, JAY_SHELL_SESSION="0"), dict(jay, JAY_SHELL_SESSION=""),
            {"ANANTA_SESSION_BACKEND": "jay", "ANANTA_SESSION_ROLE": "managed",
             "ANANTA_SESSION_PID": "4242"},
            dict(hypr, MAFU_NESTED="1"), dict(hypr, MAFU_NESTED=""),
            dict(hypr, WAYLAND_SOCKET="3"), dict(hypr, WAYLAND_SOCKET=""),
            dict(hypr, ANANTA_SESSION_ROLE="editor"),
            dict(hypr, ANANTA_SESSION_ROLE="lab"),
            dict(hypr, ANANTA_SESSION_ROLE="managed"),
            dict(hypr, ANANTA_SESSION_ROLE=""),
            dict(hypr, ANANTA_SESSION_BACKEND="jay"),
            dict(hypr, ANANTA_SESSION_BACKEND="none"),
            dict(hypr, ANANTA_SESSION_BACKEND=""),
            hypr_no_desktop, hypr_no_backend,
            dict(hypr, ANANTA_DESKTOP="0"), dict(hypr, ANANTA_DESKTOP="true"),
            dict(hypr, ANANTA_DESKTOP="1", JAY_SHELL_SESSION="1"),
            dict(hypr, JAY_SHELL_SESSION="0"), dict(hypr, JAY_SHELL_SESSION="true"),
        ]
        fetcher = FakeFetcher()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")) as identify:
            for env in cases:
                with self.subTest(env=env):
                    self.assertEqual(app.activity("octocat", env, fetcher=fetcher),
                                     app._failure("blocked"))
                    raw = encode({"account": "octocat"}) + b"\n"
                    self.assertEqual(app.execute(raw, env, fetcher=fetcher),
                                     app._failure("blocked"))
        identify.assert_not_called()
        self.assertEqual(fetcher.calls, [])
        for value in (None, 42, "env", []):
            self.assertEqual(app._preflight(value), ("blocked", ""))

    def test_allowed_contexts_identify_once_then_fetch_once(self):
        for env, report in ((JAY_ENV, JAY_REPORT), (HYPR_ENV, HYPR_REPORT)):
            with self.subTest(env=env):
                payload = encode(events("2026-12-15T10:00:00Z", "2026-12-14T23:00:00Z"))
                result, fetcher, identify = run_activity(
                    "octocat", env=env, report=report, outcomes=[payload])
                identify.assert_called_once_with(env)
                self.assertEqual(fetcher.calls, ["octocat"])
                self.assertEqual(result, ok_days([
                    {"date": "2026-12-14", "count": 1},
                    {"date": "2026-12-15", "count": 1},
                ]))

    def test_identify_mismatch_or_error_is_unverified_without_fetch(self):
        bad_reports = [
            None, {}, [], "ok",
            dict(JAY_REPORT, identityValid=False),
            dict(JAY_REPORT, identityValid=1),
            dict(JAY_REPORT, backend="hyprland"),
            dict(JAY_REPORT, role="editor"),
            dict(JAY_REPORT, role="lab"),
            dict(JAY_REPORT, role="attached"),
            dict(HYPR_REPORT, backend="jay"),
            dict(HYPR_REPORT, role="managed"),
            dict(HYPR_REPORT, identityValid=False),
            dict(HYPR_REPORT, role="lab"),
        ]
        for report in bad_reports:
            with self.subTest(report=report):
                env = HYPR_ENV if isinstance(report, dict) and report.get("role") == "managed" else JAY_ENV
                result, fetcher, identify = run_activity("octocat", env=env, report=report)
                self.assertEqual(result, app._failure("unverified"))
                identify.assert_called_once_with(env)
                self.assertEqual(fetcher.calls, [])
        for error in (OSError("no peer"), RuntimeError("bad"), ValueError("bad"),
                      TypeError("bad"), KeyError("bad")):
            with self.subTest(error=type(error).__name__):
                fetcher = FakeFetcher()
                with patch.object(app.session_identity, "identify",
                                  side_effect=error) as identify:
                    self.assertEqual(app.activity("octocat", JAY_ENV, fetcher=fetcher),
                                     app._failure("unverified"))
                identify.assert_called_once_with(JAY_ENV)
                self.assertEqual(fetcher.calls, [])


# ---------------------------------------------------------------------------
# Event summarisation, UTC dates, limits and privacy.
# ---------------------------------------------------------------------------

class SummariseTests(unittest.TestCase):
    def test_aggregates_utc_days_sorted_with_total_and_partial(self):
        payload = encode(events(
            "2026-12-15T10:00:00Z", "2026-12-13T00:00:00Z",
            "2026-12-15T23:59:59Z", "2026-12-14T12:00:00Z",
            "2026-12-13T01:02:03Z"))
        result, fetcher, _ = run_activity(outcomes=[payload])
        self.assertEqual(result, ok_days([
            {"date": "2026-12-13", "count": 2},
            {"date": "2026-12-14", "count": 1},
            {"date": "2026-12-15", "count": 2},
        ]))
        self.assertEqual(fetcher.calls, ["octocat"])

    def test_empty_sample_is_success_with_zeroes(self):
        result, _, _ = run_activity(outcomes=[b"[]"])
        self.assertEqual(result, {"ok": True, "reason": "",
                                  "days": [], "total": 0, "partial": False})

    def test_public_flag_absent_or_true_counts_false_is_ignored(self):
        payload = encode([
            event("2026-12-15T01:00:00Z", public=None),
            event("2026-12-15T02:00:00Z", public=True),
            event("2026-12-15T03:00:00Z", public=False),
        ])
        result, _, _ = run_activity(outcomes=[payload])
        self.assertEqual(result["days"], [{"date": "2026-12-15", "count": 2}])
        self.assertEqual(result["total"], 2)
        for bad in ("true", "false", 1, 0, [], {}):
            with self.subTest(public=bad):
                payload = encode([event("2026-12-15T01:00:00Z", public=bad)])
                result, _, _ = run_activity(outcomes=[payload])
                self.assertEqual(result, app._failure("protocol"))
        # public=None helper omits the key entirely, so add an explicit null.
        explicit_null = [dict(event("2026-12-15T01:00:00Z"), public=None)]
        result, _, _ = run_activity(outcomes=[encode(explicit_null)])
        self.assertEqual(result, app._failure("protocol"))

    def test_malformed_events_are_protocol(self):
        bad_payloads = [
            encode([None]), encode(["event"]), encode([[]]), encode([1]),
            encode([{"type": "PushEvent"}]), encode([{"created_at": None}]),
            encode([{"created_at": 123}]),
        ]
        for stamp in ("", "2026-12-15", "2026-12-15 00:00:00",
                      "2026-12-15T00:00:00", "2026-12-15T00:00:00+00:00",
                      "2026-12-15T00:00:00-00:00", "2026-12-15T00:00:00.000Z",
                      "2026-12-15T00:00:00z", "2026-12-15T00:00:00Z\n",
                      "2026-12-15t00:00:00Z", "2026-13-01T00:00:00Z",
                      "2026-00-01T00:00:00Z", "2026-12-00T00:00:00Z",
                      "2026-02-30T00:00:00Z", "2026-12-32T00:00:00Z",
                      "2026-12-15T24:00:00Z", "2026-12-15T00:60:00Z",
                      "2026-12-15T00:00:60Z", "0000-01-01T00:00:00Z",
                      "٢٠٢٦-١٢-١٥T00:00:00Z"):
            bad_payloads.append(encode([{"created_at": stamp, "public": True}]))
        for payload in bad_payloads:
            with self.subTest(payload=payload[:70]):
                result, _, _ = run_activity(outcomes=[payload])
                self.assertEqual(result, app._failure("protocol"))

    def test_sample_limit_100_marks_partial_and_over_100_is_rejected(self):
        ninety_nine = [event("2026-12-15T12:00:00Z") for _ in range(99)]
        result, _, _ = run_activity(outcomes=[encode(ninety_nine)])
        self.assertEqual(result["days"], [{"date": "2026-12-15", "count": 99}])
        self.assertEqual(result["total"], 99)
        self.assertIs(result["partial"], False)

        hundred = [event("2026-12-15T12:00:00Z") if i % 2 else
                   event("2026-12-14T12:00:00Z") for i in range(100)]
        result, _, _ = run_activity(outcomes=[encode(hundred)])
        self.assertEqual(result, ok_days([
            {"date": "2026-12-14", "count": 50},
            {"date": "2026-12-15", "count": 50},
        ], partial=True))
        self.assertEqual(result["total"], 100)
        self.assertIs(result["partial"], True)

        over = [event("2026-12-15T12:00:00Z") for _ in range(101)]
        result, _, _ = run_activity(outcomes=[encode(over)])
        self.assertEqual(result, app._failure("limit"))

    def test_repo_titles_and_payload_never_leave_the_backend(self):
        payload = encode(events("2026-12-15T12:00:00Z", "2026-12-14T12:00:00Z"))
        self.assertIn(SECRET.encode(), payload)
        result, _, _ = run_activity(outcomes=[payload])
        serialized = json.dumps(result, ensure_ascii=True)
        self.assertNotIn("SECRET", serialized)
        self.assertNotIn("repo", serialized.lower())
        self.assertNotIn("PushEvent", serialized)
        self.assertNotIn("payload", serialized.lower())
        self.assertEqual(set(result), {"ok", "reason", "days", "total", "partial"})
        for entry in result["days"]:
            self.assertEqual(set(entry), {"date", "count"})
            self.assertRegex(entry["date"], r"^\d{4}-\d{2}-\d{2}$")

    def test_activity_rejects_bad_fetcher_payloads_and_byte_boundaries(self):
        for outcome in ("[]", None, 42, {}, ["events"], bytearray(b"[]")):
            with self.subTest(outcome=type(outcome).__name__):
                result, _, _ = run_activity(outcomes=[outcome])
                self.assertEqual(result, app._failure("protocol"))
        for payload in (b"\xff\xfe", b"[", b"{}", b"null", b"123", b'"x"',
                        b"\xef\xbb\xbf[]", b"\x00[]", b"[] trailing"):
            with self.subTest(payload=payload[:20]):
                result, _, _ = run_activity(outcomes=[payload])
                self.assertEqual(result, app._failure("protocol"))
        with self.subTest("too many days entries"):
            payload = encode([{"date": "2026-12-%02d" % (i % 28 + 1), "count": 1}
                              for i in range(367)])
            result, _, _ = run_activity(outcomes=[payload])
            self.assertEqual(result, app._failure("limit"))

        with patch.object(app, "MAX_RESPONSE_BYTES", 64):
            exact = b"[]" + b" " * 62
            self.assertEqual(len(exact), 64)
            result, _, _ = run_activity(outcomes=[exact])
            self.assertEqual(result, ok_days([]))
            over = b"[]" + b" " * 63
            self.assertEqual(len(over), 65)
            result, _, _ = run_activity(outcomes=[over])
            self.assertEqual(result, app._failure("limit"))

    def test_fetcher_errors_map_to_fixed_reasons_without_retry(self):
        for reason in ("timeout", "http", "redirect", "limit", "protocol", "unavailable"):
            with self.subTest(reason=reason):
                result, fetcher, identify = run_activity(outcomes=[app.FetchError(reason)])
                self.assertEqual(result, app._failure(reason))
                self.assertEqual(fetcher.calls, ["octocat"])
                identify.assert_called_once_with(JAY_ENV)
        for reason in ("invalid", "bogus", "", "error", None):
            with self.subTest(reason=reason):
                fetcher = FakeFetcher([app.FetchError(reason)])
                with patch.object(app.session_identity, "identify", return_value=JAY_REPORT):
                    self.assertEqual(app.activity("octocat", JAY_ENV, fetcher=fetcher),
                                     app._failure("error"))
                self.assertEqual(fetcher.calls, ["octocat"])
        for error in (RuntimeError(SECRET), OSError("down"), ValueError("bad")):
            with self.subTest(error=type(error).__name__):
                result, fetcher, _ = run_activity(outcomes=[error])
                self.assertEqual(result, app._failure("error"))
                self.assertNotIn(SECRET, json.dumps(result))
                self.assertEqual(fetcher.calls, ["octocat"])


class TimezoneTests(unittest.TestCase):
    def test_utc_day_parsing(self):
        self.assertEqual(app._utc_day("2026-12-15T00:00:00Z"), "2026-12-15")
        self.assertEqual(app._utc_day("2026-12-15T23:59:59Z"), "2026-12-15")
        self.assertEqual(app._utc_day("2026-12-14T23:59:59Z"), "2026-12-14")
        self.assertEqual(app._utc_day("2026-01-01T00:30:00Z"), "2026-01-01")
        self.assertEqual(app._utc_day("2024-02-29T23:59:59Z"), "2024-02-29")
        for bad in ("2024-02-30T00:00:00Z", "2026-12-15T00:00:00+00:00",
                    "2026-12-15T00:00:00", None, 1):
            self.assertIsNone(app._utc_day(bad))

    def test_dates_are_utc_regardless_of_process_timezone(self):
        payload = encode(events(
            "2026-12-15T00:30:00Z", "2026-12-14T23:30:00Z",
            "2026-12-31T23:59:59Z", "2027-01-01T00:00:00Z"))
        expected = ok_days([
            {"date": "2026-12-14", "count": 1},
            {"date": "2026-12-15", "count": 1},
            {"date": "2026-12-31", "count": 1},
            {"date": "2027-01-01", "count": 1},
        ])
        zones = ("UTC", "Pacific/Kiritimati", "America/Los_Angeles",
                 "America/Sao_Paulo", "Asia/Tokyo")
        for zone in zones:
            with self.subTest(zone=zone):
                previous = os.environ.get("TZ")
                os.environ["TZ"] = zone
                if hasattr(time, "tzset"):
                    time.tzset()
                try:
                    result, _, _ = run_activity(outcomes=[payload])
                finally:
                    if previous is None:
                        os.environ.pop("TZ", None)
                    else:
                        os.environ["TZ"] = previous
                    if hasattr(time, "tzset"):
                        time.tzset()
                self.assertEqual(result, expected)


# ---------------------------------------------------------------------------
# Fixed HTTPS transport with mocked http.client / SSL.
# ---------------------------------------------------------------------------

class FakeResponse:
    def __init__(self, status=200, body=b"[]", headers=None, read_error=None):
        self.status = status
        self.body = body
        self.headers = {key.lower(): value for key, value in (headers or {}).items()}
        self.read_error = read_error
        self.read_amounts = []

    def getheader(self, name, default=None):
        if isinstance(name, str):
            return self.headers.get(name.lower(), default)
        return default

    def read(self, amount=-1):
        self.read_amounts.append(amount)
        if self.read_error is not None:
            raise self.read_error
        if amount is None or amount < 0:
            return self.body
        return self.body[:amount]


class FakeConnection:
    def __init__(self, response=None, *, request_error=None,
                 response_error=None, close_error=None):
        self.response = response
        self.request_error = request_error
        self.response_error = response_error
        self.close_error = close_error
        self.requests = []
        self.response_calls = 0
        self.closed = 0

    def request(self, method, target, headers=None, **kwargs):
        self.requests.append((method, target, dict(headers or {}), dict(kwargs)))
        if self.request_error is not None:
            raise self.request_error

    def getresponse(self):
        self.response_calls += 1
        if self.response_error is not None:
            raise self.response_error
        return self.response

    def close(self):
        self.closed += 1
        if self.close_error is not None:
            raise self.close_error


class Transport:
    def __init__(self, connection):
        self.connection = connection
        self.inits = []

    def __call__(self, host, port=None, **kwargs):
        self.inits.append((host, port, dict(kwargs)))
        return self.connection


def call_fetch(connection, account="octocat", *, timeout=None, max_bytes=None,
               context="SENTINEL", extra_env=None):
    transport = Transport(connection)
    contexts = []

    def make_context(*args, **kwargs):
        contexts.append((args, kwargs))
        return context

    kwargs = {}
    if timeout is not None:
        kwargs["timeout"] = timeout
    if max_bytes is not None:
        kwargs["max_bytes"] = max_bytes
    patch_env = patch.dict(os.environ, extra_env or {})
    with patch_env, \
            patch.object(app.http.client, "HTTPSConnection", transport), \
            patch.object(app.ssl, "create_default_context", side_effect=make_context):
        try:
            body, error = app._default_fetch(account, **kwargs), None
        except app.FetchError as exc:
            body, error = None, exc.reason
    return body, error, transport, contexts


class TransportTests(unittest.TestCase):
    def test_fixed_host_port_target_headers_timeout_and_close(self):
        payload = b'[{"created_at":"2026-12-15T12:00:00Z","public":true}]'
        conn = FakeConnection(FakeResponse(200, payload, {
            "Content-Length": str(len(payload)), "Content-Type": "application/json"}))
        secrets = {
            "GITHUB_TOKEN": "ghp_" + SECRET, "GH_TOKEN": "ghp_" + SECRET,
            "HTTP_PROXY": "http://proxy.invalid:3128",
            "HTTPS_PROXY": "http://proxy.invalid:3128",
            "ALL_PROXY": "socks5://proxy.invalid:1080",
            "NO_PROXY": "*", "http_proxy": "http://proxy.invalid:3128",
            "https_proxy": "http://proxy.invalid:3128",
        }
        body, error, transport, contexts = call_fetch(conn, extra_env=secrets)
        self.assertIsNone(error)
        self.assertEqual(body, payload)
        self.assertEqual(len(transport.inits), 1)
        host, port, kwargs = transport.inits[0]
        self.assertEqual((host, port), ("api.github.com", 443))
        self.assertEqual(set(kwargs), {"timeout", "context"})
        self.assertEqual(kwargs["timeout"], app.REQUEST_TIMEOUT)
        self.assertEqual(kwargs["context"], "SENTINEL")
        self.assertEqual(contexts, [((), {})])

        self.assertEqual(len(conn.requests), 1)
        method, target, headers, request_kwargs = conn.requests[0]
        self.assertEqual(method, "GET")
        self.assertEqual(target, "/users/octocat/events/public?per_page=100")
        self.assertEqual(request_kwargs, {})
        self.assertEqual(headers, {
            "Accept": "application/vnd.github+json",
            "User-Agent": "ananta-forge-activity",
        })
        self.assertEqual(set(headers), {"Accept", "User-Agent"})
        lowered = {key.lower() for key in headers}
        for banned in ("authorization", "cookie", "proxy-authorization",
                       "x-github-token", "private-token", "x-api-key", "host"):
            self.assertNotIn(banned, lowered)
        joined = json.dumps([transport.inits, conn.requests], default=str)
        self.assertNotIn(SECRET, joined)
        self.assertNotIn("proxy.invalid", joined)
        self.assertEqual(conn.closed, 1)
        self.assertEqual(conn.response.read_amounts, [app.MAX_RESPONSE_BYTES + 1])

    def test_real_tls_context_verifies_certificates_and_hostname(self):
        conn = FakeConnection(FakeResponse(200, b"[]"))
        transport = Transport(conn)
        with patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.invalid:1"}), \
                patch.object(app.http.client, "HTTPSConnection", transport):
            self.assertEqual(app._default_fetch("octocat"), b"[]")
        self.assertEqual(len(transport.inits), 1)
        host, port, kwargs = transport.inits[0]
        self.assertEqual((host, port), ("api.github.com", 443))
        context = kwargs["context"]
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        self.assertNotIn("proxy", str(kwargs).lower() + host)

    def test_custom_timeout_and_max_bytes_are_forwarded(self):
        conn = FakeConnection(FakeResponse(200, b"12345"))
        body, error, transport, _ = call_fetch(conn, timeout=1.25, max_bytes=5)
        self.assertEqual((body, error), (b"12345", None))
        self.assertEqual(transport.inits[0][2]["timeout"], 1.25)
        self.assertEqual(conn.response.read_amounts, [6])
        for limit in (0, -1, "10", None):
            if limit is None:
                continue
            with self.subTest(limit=limit):
                conn = FakeConnection(FakeResponse(200, b"[]"))
                body, error, transport, _ = call_fetch(conn, max_bytes=limit)
                self.assertEqual(error, "error")
                self.assertEqual(transport.inits, [])
        self.assertLessEqual(app.REQUEST_TIMEOUT, 5.0)

    def test_redirects_are_refused_without_following(self):
        for status in (300, 301, 302, 303, 304, 307, 308):
            with self.subTest(status=status):
                conn = FakeConnection(FakeResponse(status, b"[]", {
                    "Location": "https://evil.invalid/users/octocat/events/public"}))
                body, error, transport, _ = call_fetch(conn)
                self.assertEqual((body, error), (None, "redirect"))
                self.assertEqual(len(conn.requests), 1)
                self.assertEqual(conn.response.read_amounts, [])
                self.assertEqual(conn.closed, 1)
                self.assertEqual(len(transport.inits), 1)

    def test_non_200_statuses_are_http_errors(self):
        for status in (201, 204, 400, 401, 403, 404, 410, 422, 429, 500, 502, 503):
            with self.subTest(status=status):
                conn = FakeConnection(FakeResponse(status, b"[]", {"Content-Length": "2"}))
                body, error, _, _ = call_fetch(conn)
                self.assertEqual((body, error), (None, "http"))
                self.assertEqual(conn.response.read_amounts, [])
                self.assertEqual(conn.closed, 1)

    def test_declared_content_length_over_limit_is_refused_before_read(self):
        for declared in (str(app.MAX_RESPONSE_BYTES + 1), "999999999999999999999"):
            with self.subTest(declared=declared[:12]):
                conn = FakeConnection(FakeResponse(200, b"[]", {"Content-Length": declared}))
                body, error, _, _ = call_fetch(conn)
                self.assertEqual((body, error), (None, "limit"))
                self.assertEqual(conn.response.read_amounts, [])
                self.assertEqual(conn.closed, 1)
        conn = FakeConnection(FakeResponse(200, b"[]", {"Content-Length": "99"}))
        body, error, _, _ = call_fetch(conn, max_bytes=98)
        self.assertEqual((body, error), (None, "limit"))
        self.assertEqual(conn.response.read_amounts, [])
        for bad in ("abc", "-1", "", "2, 2", "1.5"):
            with self.subTest(declared=bad):
                conn = FakeConnection(FakeResponse(200, b"[]", {"Content-Length": bad}))
                _, error, _, _ = call_fetch(conn)
                self.assertEqual(error, "protocol")
                self.assertEqual(conn.closed, 1)

    def test_body_byte_limit_with_and_without_content_length(self):
        conn = FakeConnection(FakeResponse(200, b"x" * 66))
        body, error, _, _ = call_fetch(conn, max_bytes=65)
        self.assertEqual((body, error), (None, "limit"))
        self.assertEqual(conn.response.read_amounts, [66])
        self.assertEqual(conn.closed, 1)
        conn = FakeConnection(FakeResponse(200, b"x" * 65, {"Content-Length": "65"}))
        body, error, _, _ = call_fetch(conn, max_bytes=65)
        self.assertEqual((body, error), (b"x" * 65, None))
        self.assertEqual(conn.response.read_amounts, [66])
        # Lies about a small length but streams more than the limit.
        conn = FakeConnection(FakeResponse(200, b"x" * 66, {"Content-Length": "10"}))
        body, error, _, _ = call_fetch(conn, max_bytes=65)
        self.assertEqual((body, error), (None, "limit"))
        self.assertEqual(conn.closed, 1)
        # Non-bytes read result is a protocol error.
        conn = FakeConnection(FakeResponse(200, "[]"))
        body, error, _, _ = call_fetch(conn)
        self.assertEqual((body, error), (None, "protocol"))
        conn = FakeConnection(FakeResponse(200, bytearray(b"[]")))
        body, error, _, _ = call_fetch(conn)
        self.assertEqual((body, error), (b"[]", None))

    def test_timeouts_and_transport_failures_map_fail_closed(self):
        timeout_errors = (socket.timeout("slow"), TimeoutError("slow"))
        for error in timeout_errors:
            for where in ("request", "getresponse", "read"):
                with self.subTest(error=type(error).__name__, where=where):
                    conn = FakeConnection(
                        FakeResponse(200, b"[]", read_error=error if where == "read" else None),
                        request_error=error if where == "request" else None,
                        response_error=error if where == "getresponse" else None)
                    body, reason, _, _ = call_fetch(conn)
                    self.assertEqual((body, reason), (None, "timeout"))
                    self.assertEqual(conn.closed, 1)
                    self.assertEqual(len(conn.requests), 1)
        failures = (
            ConnectionRefusedError("refused"), ConnectionResetError("reset"),
            OSError("net"), ssl.SSLError("tls"), ssl.SSLCertVerificationError("cert"),
            app.http.client.HTTPException("bad"), app.http.client.IncompleteRead(b""),
            app.http.client.BadStatusLine("x"), ValueError("bad"),
        )
        for error in failures:
            for where in ("request", "getresponse", "read"):
                with self.subTest(error=type(error).__name__, where=where):
                    conn = FakeConnection(
                        FakeResponse(200, b"[]", read_error=error if where == "read" else None),
                        request_error=error if where == "request" else None,
                        response_error=error if where == "getresponse" else None)
                    body, reason, _, _ = call_fetch(conn)
                    self.assertEqual((body, reason), (None, "unavailable"))
                    self.assertEqual(conn.closed, 1)
                    self.assertEqual(len(conn.requests), 1)

    def test_close_errors_never_mask_success_or_failure(self):
        conn = FakeConnection(FakeResponse(200, b"[]"), close_error=OSError("close"))
        self.assertEqual(call_fetch(conn)[:2], (b"[]", None))
        conn = FakeConnection(FakeResponse(200, b"x" * 10), close_error=OSError("close"))
        self.assertEqual(call_fetch(conn, max_bytes=5)[:2], (None, "limit"))

    def test_invalid_account_never_opens_a_connection(self):
        transport = Transport(FakeConnection(FakeResponse(200, b"[]")))
        with patch.object(app.http.client, "HTTPSConnection", transport), \
                patch.object(app.ssl, "create_default_context",
                             side_effect=AssertionError("tls")):
            for account in ("../octocat", "octo/cat", "a--b", "", "a" * 40):
                with self.subTest(account=account), self.assertRaises(app.FetchError) as caught:
                    app._default_fetch(account)
                self.assertEqual(caught.exception.reason, "invalid")
        self.assertEqual(transport.inits, [])

    def test_default_fetch_feeds_activity_end_to_end(self):
        payload = encode(events("2026-12-15T12:00:00Z"))
        conn = FakeConnection(FakeResponse(200, payload, {"Content-Length": str(len(payload))}))
        transport = Transport(conn)
        with patch.object(app.http.client, "HTTPSConnection", transport), \
                patch.object(app.ssl, "create_default_context", return_value="CTX"), \
                patch.object(app.session_identity, "identify", return_value=JAY_REPORT) as identify:
            result = app.activity("octocat", JAY_ENV)
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(result, ok_days([{"date": "2026-12-15", "count": 1}]))
        self.assertEqual(len(conn.requests), 1)
        self.assertEqual(conn.closed, 1)


# ---------------------------------------------------------------------------
# CLI entrypoint: one JSON line, exit codes, no logs.
# ---------------------------------------------------------------------------

class BrokenStream:
    def __init__(self, fail_write=False, fail_flush=False):
        self.fail_write = fail_write
        self.fail_flush = fail_flush
        self.written = ""
        self.flushed = 0

    def write(self, text):
        if self.fail_write:
            raise BrokenPipeError("closed")
        self.written += text
        return len(text)

    def flush(self):
        self.flushed += 1
        if self.fail_flush:
            raise OSError("flush")


class NoRead:
    def read(self, size=-1):
        raise AssertionError("stdin must not be read")

    def readline(self, size=-1):
        raise AssertionError("stdin must not be read")


class OpenPipe:
    """A stdin that stays open after one line: read() would block forever."""

    def __init__(self, line):
        self.line = line
        self.calls = []

    def readline(self, size=-1):
        self.calls.append(size)
        return self.line[:size] if size is not None and size >= 0 else self.line

    def read(self, size=-1):
        raise AssertionError("must not wait for EOF on an open pipe")


class MainTests(unittest.TestCase):
    def test_main_prints_one_json_line_and_returns_zero_on_success(self):
        payload = encode(events("2026-12-15T12:00:00Z", "2026-12-15T13:00:00Z"))
        fetcher = FakeFetcher([payload])
        stream = io.StringIO()
        with patch.object(app.session_identity, "identify", return_value=JAY_REPORT) as identify, \
                patch("sys.stderr", new_callable=io.StringIO) as err, \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            code = app.main([], env=JAY_ENV, fetcher=fetcher,
                            stream=stream, input_stream=io.BytesIO(b'{"account":"octocat"}\n'))
        self.assertEqual(code, 0)
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(fetcher.calls, ["octocat"])
        text = stream.getvalue()
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text), ok_days([{"date": "2026-12-15", "count": 2}]))
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(out.getvalue(), "")

    def test_main_failures_print_json_and_exit_one(self):
        cases = [
            (b'{"account":"bad_name"}\n', JAY_ENV, "invalid"),
            (b"not json\n", JAY_ENV, "usage"),
            (b'{"account":"octocat"}\n', dict(JAY_ENV, MAFU_NESTED="1"), "blocked"),
            (b'{"account":"octocat"}\n', dict(JAY_ENV, WAYLAND_SOCKET=""), "blocked"),
        ]
        for raw, env, expected in cases:
            with self.subTest(expected=expected, env=env.get("MAFU_NESTED", env.get("WAYLAND_SOCKET", ""))):
                fetcher = FakeFetcher()
                stream = io.StringIO()
                with patch.object(app.session_identity, "identify",
                                  side_effect=AssertionError("identify") if expected in ("invalid", "usage", "blocked") else None):
                    code = app.main([], env=env, fetcher=fetcher,
                                    stream=stream, input_stream=io.BytesIO(raw))
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(stream.getvalue()), app._failure(expected))
                self.assertEqual(stream.getvalue().count("\n"), 1)
                self.assertEqual(fetcher.calls, [])

    def test_main_accepts_text_input_stream_and_unverified(self):
        stream = io.StringIO()
        with patch.object(app.session_identity, "identify", return_value={"identityValid": False}) as identify:
            code = app.main([], env=JAY_ENV, fetcher=FakeFetcher(), stream=stream,
                            input_stream=io.StringIO('{"account":"octocat"}\n'))
        self.assertEqual(code, 1)
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(json.loads(stream.getvalue()), app._failure("unverified"))

    def test_main_reads_only_one_bounded_line_from_an_open_pipe(self):
        pipe = OpenPipe(b'{"account":"octocat"}\n')
        stream = io.StringIO()
        with patch.object(app.session_identity, "identify", return_value=JAY_REPORT):
            code = app.main([], env=JAY_ENV, fetcher=FakeFetcher([encode([])]),
                            stream=stream, input_stream=pipe)
        self.assertEqual(code, 0)
        self.assertEqual(pipe.calls, [app.MAX_INPUT_BYTES + 1])
        self.assertEqual(json.loads(stream.getvalue()), ok_days([]))
        # An unterminated line over the limit is rejected from the bound alone.
        pipe = OpenPipe(b"a" * (app.MAX_INPUT_BYTES + 1))
        stream = io.StringIO()
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")):
            code = app.main([], env=JAY_ENV, fetcher=FakeFetcher(),
                            stream=stream, input_stream=pipe)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stream.getvalue()), app._failure("usage"))

    def test_main_rejects_arguments_and_oversized_stdin_without_reading(self):
        for argv in (["x"], ["--account", "octocat"], [""], [1]):
            with self.subTest(argv=argv):
                stream = io.StringIO()
                with patch.object(app.session_identity, "identify",
                                  side_effect=AssertionError("identify")):
                    code = app.main(argv, env=JAY_ENV, fetcher=FakeFetcher(),
                                    stream=stream, input_stream=NoRead())
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(stream.getvalue()), app._failure("usage"))
        stream = io.StringIO()
        too_big = b'{"account":"' + b"a" * (app.MAX_INPUT_BYTES + 5) + b'"}'
        with patch.object(app.session_identity, "identify",
                          side_effect=AssertionError("identify")):
            code = app.main([], env=JAY_ENV, fetcher=FakeFetcher(),
                            stream=stream, input_stream=io.BytesIO(too_big))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stream.getvalue()), app._failure("usage"))

    def test_main_catches_internal_errors_and_broken_pipes(self):
        with patch.object(app, "execute", side_effect=RuntimeError(SECRET)):
            stream = io.StringIO()
            code = app.main([], env=JAY_ENV, stream=stream,
                            input_stream=io.BytesIO(b'{"account":"octocat"}\n'))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stream.getvalue()), app._failure("error"))
        self.assertNotIn(SECRET, stream.getvalue())
        for stream in (BrokenStream(fail_write=True), BrokenStream(fail_flush=True)):
            with patch.object(app, "execute", return_value=ok_days([])):
                code = app.main([], env=JAY_ENV, stream=stream,
                                input_stream=io.BytesIO(b'{"account":"octocat"}\n'))
            self.assertEqual(code, 0)
        # Reading stdin failing is also contained to one JSON line.
        class BadInput:
            def readline(self, size=-1):
                raise OSError("stdin")
        stream = io.StringIO()
        self.assertEqual(app.main([], env=JAY_ENV, stream=stream, input_stream=BadInput()), 1)
        self.assertEqual(json.loads(stream.getvalue()), app._failure("error"))

    def test_output_is_ascii_json_with_fixed_key_order(self):
        stream = io.StringIO()
        with patch.object(app.session_identity, "identify", return_value=JAY_REPORT), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            app.main([], env=JAY_ENV, fetcher=FakeFetcher([encode([])]),
                     stream=stream, input_stream=io.BytesIO(b'{"account":"octocat"}'))
        self.assertEqual(out.getvalue(), "")
        line = stream.getvalue()
        self.assertTrue(line.isascii())
        parsed = json.loads(line)
        self.assertEqual(list(parsed), ["ok", "reason", "days", "total", "partial"])
        # Same shape from the real stdout path when no stream is supplied.
        with patch.object(app.session_identity, "identify", return_value=JAY_REPORT), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            code = app.main([], env=JAY_ENV, fetcher=FakeFetcher([encode([])]),
                            input_stream=io.BytesIO(b'{"account":"octocat"}'))
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), line)


class StaticSourceTests(unittest.TestCase):
    def test_backend_source_has_no_logging_cache_or_extra_network_clients(self):
        source = (ROOT / "forge_activity.py").read_text(encoding="utf-8")
        code = re.sub(r'""".*?"""', "", source, flags=re.S)
        code = re.sub(r"#[^\n]*", "", code)
        for banned in (r"\blogging\b", r"\bprint\s*\(", r"\bopen\s*\(", r"urlopen",
                       r"\brequests\b", r"\bhttpx\b", r"\bsocket\.create_connection\b",
                       r"\burllib\.request\b", r"\bos\.remove\b", r"\bshutil\b",
                       r"\bsubprocess\b"):
            self.assertIsNone(re.search(banned, code), banned)
        for required in ("session_identity.identify", "ssl.create_default_context",
                         "http.client.HTTPSConnection", "per_page=100",
                         "MAFU_NESTED", "JAY_SHELL_SESSION", "ANANTA_DESKTOP",
                         "Content-Length", "events/public"):
            self.assertIn(required, source)
        # No caller-supplied headers, tokens or proxy handling.
        self.assertNotIn("Authorization", code)
        self.assertNotIn("Cookie", code)
        self.assertNotIn("ProxyHandler", code)
        self.assertNotIn("redirect_request", code)
        self.assertNotIn("setdefaulttimeout", code)
        self.assertNotIn("CERT_NONE", code)
        self.assertNotIn("check_hostname = False", code)


class ForgeTileStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "ForgeTile.qml").read_text(encoding="utf-8")
        cls.code = re.sub(r"//[^\n]*", "", cls.source)
        cls.strings = set(re.findall(r'(?:I18n\.t|copy)\(\s*"((?:[^"\\]|\\.)*)"', cls.source))
        cls.plurals = re.findall(
            r'I18n\.n\([^,]+,\s*"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"', cls.source)

    def test_widget_declares_contract_sizes_and_theme(self):
        self.assertTrue(self.source.startswith("pragma ComponentBehavior: Bound\n"))
        imports = re.findall(r"^import\s+(.+)$", self.source, flags=re.M)
        self.assertEqual(imports, ["QtQuick", "QtQuick.Controls as Controls",
                                   "Quickshell", "Quickshell.Io"])
        for needle in ("required property var wall", "wideWidth: 540",
                       "wideHeight: 180", "compactWidth: 300",
                       "compactHeight: 210", "setup.forgeAccount",
                       "setup.forgeTile", "wall.surface",
                       "theme.curve", "theme.accent", "theme.accentText",
                       "theme.ink"):
            self.assertIn(needle, self.source, needle)
        self.assertRegex(self.code, r"\bItem\s*\{\s*\n\s*id:\s*tile\b")
        self.assertIn("radius: Math.min(30, tile.theme ? tile.theme.curve : 22)",
                      self.source)

    def test_only_explicit_refresh_and_no_timers_or_automatic_reads(self):
        for banned in (r"\bTimer\b", r"Component\.onCompleted", r"\bfetch\s*\(",
                       r"XMLHttpRequest", r"\bWebSocket\b", r"\bFileView\b",
                       r"\bFolderListModel\b"):
            self.assertIsNone(re.search(banned, self.code), banned)
        # refresh() is defined once and called only from the widget's own
        # button handlers, never from lifecycle/permission/account hooks.
        self.assertEqual(len(re.findall(r"function\s+refresh\s*\(", self.code)), 1)
        callers = [line.strip() for line in self.code.splitlines()
                   if re.search(r"\brefresh\s*\(\s*\)", line)
                   and not line.strip().startswith("function refresh")]
        self.assertEqual(len(callers), 5)
        for line in callers:
            self.assertRegex(line, r"^(Accessible\.onPressAction|Keys\.on\w+Pressed|onClicked):|^tile\.refresh\(\)$")
        self.assertIn("onAccountChanged: cancel()", self.source)
        self.assertIn("onPermittedChanged: if (!permitted) cancel()", self.source)

    def test_process_is_fixed_stdin_json_and_stale_results_are_discarded(self):
        for needle in ('(Quickshell.env("ANANTA_PYTHON") || "python3"), "-B", Quickshell.shellPath("forge_activity.py")',
                       "stdinEnabled: true", "waitForEnd: true",
                       'JSON.stringify({ account: worker.requestAccount }) + "\\n"',
                       "worker.requestSerial !== tile.serial",
                       "!tile.permitted || worker.requestAccount !== tile.account",
                       "if (worker.running) worker.running = false",
                       "if (!permitted) cancel()", "onAccountChanged: cancel()",
                       "Component.onDestruction"):
            self.assertIn(needle, self.source, needle)
        self.assertIn("worker.running = true", self.source)
        self.assertEqual(len(re.findall(r"\bProcess\s*\{", self.code)), 1)

    def test_gate_covers_session_lock_edit_record_preview_and_lab(self):
        for needle in ("tools.services?.desktop === true",
                       "guard.locked === false", "guard.secure === false",
                       "tools.recording !== true", "wall.editing !== true",
                       'tools.page !== "lock-preview"',
                       "host.editorVisible !== true", "host.expanded !== true",
                       'host.compositor?.role !== "lab"',
                       'Quickshell.env("MAFU_NESTED") !== "1"',
                       'Quickshell.env("WAYLAND_SOCKET")',
                       'mode === "wide" || mode === "compact"'):
            self.assertIn(needle, self.source, needle)

    def test_honest_copy_heatmap_tooltips_errors_and_glyphs(self):
        for needle in ('copy("Atualizar")', 'copy("Tentar de novo")',
                       "Controls.ToolTip.visible: hover.containsMouse",
                       "Controls.ToolTip.text", "I18n.tooltip(", "heatDays",
                       "heatGrid", "Repeater", "sampleLine", "failureText",
                       "evento público"):
            self.assertIn(needle, self.source, needle)
        for word in ("contribui", "Contribui"):
            self.assertNotIn(word, self.source)
        # Glyphs are from the bundled symbol font.
        glyphs = {"public", "refresh", "sync"}
        self.assertEqual(set(re.findall(r'text: "([a-z_]+)"', self.source)) - {"GitHub"},
                         {"public"})
        self.assertIn('text: "public"', self.source)
        for glyph in ("refresh", "sync"):
            self.assertIn('"%s"' % glyph, self.source)
        self.assertTrue(glyphs <= {"public", "refresh", "sync"})
        self.assertEqual(self.plurals, [("%1 evento público", "%1 eventos públicos")])
        # Required PT strings the coordinator must add to Translations.js.
        required = {
            "Atualizando…",
            "Tentar de novo",
            "Atualizar",
            "Defina o usuário público nos ajustes.",
            "Eventos públicos de @%1 · amostra da API (até 100), não o total do perfil.",
            "Amostra da API: até 100 eventos.",
            "Amostra parcial.",
            "eventos públicos (amostra)",
            "Não foi possível consultar o GitHub.",
        }
        self.assertTrue(required <= self.strings,
                        sorted(required - self.strings))
        # The account regex in QML matches the backend's public-name rule.
        self.assertIn("/^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$/", self.source)
        self.assertIn("value.length >= 1 && value.length <= 39", self.source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
