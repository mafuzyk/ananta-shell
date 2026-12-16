"""Keyboard panel state contract: mocks only, no real session, IPC or /sys."""
import copy
import json
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import keyboard_state as app


JAY_ENV = {"JAY_SHELL_SESSION": "1", "HOME": "/nonexistent",
           "XDG_RUNTIME_DIR": "/nonexistent", "WAYLAND_DISPLAY": "wayland-9"}
HYPR_ENV = {"ANANTA_DESKTOP": "1", "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_SESSION_ROLE": "attached", "HOME": "/nonexistent",
            "XDG_RUNTIME_DIR": "/nonexistent", "WAYLAND_DISPLAY": "wayland-9",
            "HYPRLAND_INSTANCE_SIGNATURE": "synthetic"}
JAY_REPORT = {"version": 1, "identityValid": True, "backend": "jay",
              "role": "managed", "reason": ""}


def keyboard(*, main=True, layout="us,br", variant=",intl", index=0,
             keymap="English (US)", caps=True, num=False, **extra):
    row = {"address": "0xdeadbeef", "name": "Secret Keyboard",
           "rules": "secret_rules", "model": "secret_model", "options": "secret_options",
           "layout": layout, "variant": variant, "active_layout_index": index,
           "active_keymap": keymap, "capsLock": caps, "numLock": num, "main": main}
    row.update(extra)
    return row


def devices(*keyboards):
    return {"mice": [{"address": "0x11111111", "name": "Secret Mouse"}],
            "keyboards": list(keyboards),
            "tablets": [], "touch": [], "switches": []}


class FakePeer:
    def __init__(self, query=None, call=None):
        self.queries = []
        self.calls = []
        self._query = query
        self._call = call

    def query(self, name):
        self.queries.append(name)
        if name != "devices":
            raise AssertionError(name)
        value = self._query(len(self.queries)) if callable(self._query) else self._query
        if isinstance(value, BaseException):
            raise value
        return copy.deepcopy(value)

    def call(self, message):
        self.calls.append(message)
        if self._call is None:
            return "ok"
        value = self._call(message)
        if isinstance(value, BaseException):
            raise value
        return value


class Gates(unittest.TestCase):
    def test_result_shape_and_usage(self):
        with patch.object(app.session_identity, "identify", side_effect=AssertionError("probe")), \
                patch.object(app.hypr_settings, "Connection", side_effect=AssertionError("connect")), \
                patch.object(app, "_jay_leds", side_effect=AssertionError("leds")):
            result = app.run("toggle", JAY_ENV)
        self.assertEqual(list(result), list(app.RESULT_KEYS))
        self.assertEqual(result, app._result(reason="usage"))
        self.assertFalse(result["ok"])

    def test_refusals_happen_before_identify_ipc_or_leds(self):
        jay = JAY_ENV
        hypr = HYPR_ENV
        hypr_no_desktop = dict(hypr)
        hypr_no_desktop.pop("ANANTA_DESKTOP")
        cases = [
            dict(jay, MAFU_NESTED="1"), dict(jay, MAFU_NESTED=""),
            dict(jay, WAYLAND_SOCKET="7"), dict(jay, WAYLAND_SOCKET=""),
            dict(jay, ANANTA_SESSION_ROLE="editor"),
            dict(jay, ANANTA_SESSION_ROLE="lab"),
            {"HOME": "/nonexistent"},  # implied editor, no legacy opt-in
            dict(jay, ANANTA_SESSION_ROLE="attached"),
            dict(jay, ANANTA_SESSION_BACKEND="hyprland"),
            dict(hypr, MAFU_NESTED="1"), dict(hypr, MAFU_NESTED=""),
            dict(hypr, WAYLAND_SOCKET="3"), dict(hypr, WAYLAND_SOCKET=""),
            dict(hypr, ANANTA_SESSION_ROLE="editor"),
            dict(hypr, ANANTA_SESSION_ROLE="lab"),
            dict(hypr, ANANTA_SESSION_ROLE="managed"),
            hypr_no_desktop,
            dict(hypr, ANANTA_DESKTOP="0"), dict(hypr, ANANTA_DESKTOP="true"),
            dict(hypr, ANANTA_SESSION_BACKEND="jay"),
        ]
        with patch.object(app.session_identity, "identify", side_effect=AssertionError("probe")) as identify, \
                patch.object(app.hypr_settings, "Connection", side_effect=AssertionError("connect")) as connect, \
                patch.object(app, "_jay_leds", side_effect=AssertionError("leds")) as leds:
            for env in cases:
                for action in ("read", "next"):
                    with self.subTest(env=env, action=action):
                        result = app.run(action, env)
                        self.assertEqual(list(result), list(app.RESULT_KEYS))
                        self.assertFalse(result["ok"])
                        self.assertEqual(result["reason"], "blocked")
                        self.assertEqual(result["backend"], "")
                        self.assertEqual(result["layout"], "")
                        self.assertEqual(result["variant"], "")
                        self.assertEqual(result["name"], "")
                        self.assertIsNone(result["caps"])
                        self.assertIsNone(result["num"])
                        self.assertIsNone(result["scroll"])
                        self.assertIs(result["canSwitch"], False)
            identify.assert_not_called()
            connect.assert_not_called()
            leds.assert_not_called()


class JayBackend(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ananta-kbd-", dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def led(self, dirname, kind, content):
        folder = self.root / dirname
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "brightness").write_text(content)

    def read(self, root=None):
        with patch.object(app.session_identity, "identify", return_value=JAY_REPORT) as identify:
            result = app.run("read", JAY_ENV, leds_root=self.root if root is None else root)
            identify.assert_called_once_with(JAY_ENV)
            return result

    def test_reads_brightness_and_leaves_layout_to_qml(self):
        self.led("input4::capslock", "capslock", "1\n")
        self.led("input4::numlock", "numlock", "0\n")
        self.led("input9::scrolllock", "scrolllock", "1")
        (self.root / "input4::capslock" / "other").write_text("ignored")
        (self.root / "not-input::capslock").mkdir()
        result = self.read()
        self.assertEqual(result, {
            "ok": True, "reason": "", "backend": "jay", "layout": "",
            "variant": "", "name": "", "caps": True, "num": False,
            "scroll": True, "canSwitch": False})

    def test_ambiguous_invalid_or_missing_leds_are_null(self):
        self.led("input1::capslock", "capslock", "1\n")
        self.led("input2::capslock", "capslock", "1\n")
        self.led("input1::numlock", "numlock", "2\n")
        self.led("input1::scrolllock", "scrolllock", "1\n")
        self.led("input2::scrolllock", "scrolllock", "0\n")
        result = self.read()
        self.assertTrue(result["ok"])
        self.assertIsNone(result["caps"])
        self.assertIsNone(result["num"])
        self.assertIsNone(result["scroll"])
        self.assertFalse(result["canSwitch"])
        # Missing LED root is unknown, not a fallback to any other path.
        result = self.read(self.root / "absent")
        self.assertTrue(result["ok"])
        self.assertIsNone(result["caps"])
        self.assertIsNone(result["num"])
        self.assertIsNone(result["scroll"])

    def test_non_regular_symlink_and_oversized_brightness_are_null(self):
        outside = self.root / "outside"
        outside.write_text("1\n")
        self.led("input1::capslock", "capslock", "9")
        (self.root / "input1::capslock" / "brightness").unlink()
        (self.root / "input1::capslock" / "brightness").symlink_to(outside)
        folder = self.root / "input2::numlock"
        folder.mkdir()
        (folder / "brightness").write_text("1" * 100)
        folder = self.root / "input3::scrolllock"
        folder.mkdir()
        (folder / "brightness").mkdir()  # not a regular file
        result = self.read()
        self.assertTrue(result["ok"])
        self.assertIsNone(result["caps"])
        self.assertIsNone(result["num"])
        self.assertIsNone(result["scroll"])

    def test_next_is_unsupported_and_reads_no_leds(self):
        with patch.object(app.session_identity, "identify", return_value=JAY_REPORT) as identify, \
                patch.object(app, "_jay_leds", side_effect=AssertionError("leds")):
            result = app.run("next", JAY_ENV, leds_root=self.root)
        identify.assert_called_once_with(JAY_ENV)
        self.assertEqual(result, {
            "ok": False, "reason": "unsupported", "backend": "jay", "layout": "",
            "variant": "", "name": "", "caps": None, "num": None, "scroll": None,
            "canSwitch": False})

    def test_identity_errors_are_unverified_and_never_read_leds(self):
        reports = [None, {}, dict(JAY_REPORT, identityValid=False),
                   dict(JAY_REPORT, backend="hyprland"),
                   dict(JAY_REPORT, role="lab"), dict(JAY_REPORT, role="editor")]
        errors = [OSError("no peer"), RuntimeError("bad"), ValueError("bad")]
        with patch.object(app, "_jay_leds", side_effect=AssertionError("leds")):
            for report in reports:
                with self.subTest(report=report), \
                        patch.object(app.session_identity, "identify", return_value=report):
                    result = app.run("read", JAY_ENV, leds_root=self.root)
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["reason"], "unverified")
                    self.assertIsNone(result["caps"])
            for error in errors:
                with self.subTest(error=type(error).__name__), \
                        patch.object(app.session_identity, "identify", side_effect=error):
                    result = app.run("read", JAY_ENV, leds_root=self.root)
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["reason"], "unverified")


class HyprlandRead(unittest.TestCase):
    def call_read(self, payload):
        peer = FakePeer(query=payload)
        with patch.object(app.hypr_settings, "Connection", return_value=peer) as connect, \
                patch.object(app.session_identity, "identify", side_effect=AssertionError("double probe")):
            result = app.run("read", HYPR_ENV)
        connect.assert_called_once_with(HYPR_ENV)
        return result, peer

    def test_maps_active_index_and_never_exposes_device_fields(self):
        payload = devices(
            keyboard(main=False, layout="de", variant="", index=0, keymap="German"),
            keyboard(main=True, layout="us,br", variant=",intl", index=1,
                     keymap="Portuguese (Brazil)", caps=True, num=False),
            keyboard(main=False, layout="fr", variant="", index=0, keymap="French"))
        result, peer = self.call_read(payload)
        self.assertEqual(result, {
            "ok": True, "reason": "", "backend": "hyprland", "layout": "br",
            "variant": "intl", "name": "Portuguese (Brazil)", "caps": True,
            "num": False, "scroll": None, "canSwitch": True})
        self.assertEqual(peer.queries, ["devices"])
        self.assertEqual(peer.calls, [])
        encoded = json.dumps(result, ensure_ascii=False)
        for secret in ("0xdeadbeef", "0x11111111", "Secret Keyboard", "Secret Mouse",
                       "secret_rules", "secret_model", "secret_options",
                       "address", "rules", "model", "options", "main"):
            self.assertNotIn(secret, encoded)

    def test_single_layout_variants_padding_and_unknown_leds(self):
        payload = devices(keyboard(layout="us", variant="", index=0,
                                   keymap="English (US)", capsLock="yes", numLock=1))
        result, peer = self.call_read(payload)
        self.assertTrue(result["ok"])
        self.assertEqual(result["layout"], "us")
        self.assertEqual(result["variant"], "")
        self.assertEqual(result["name"], "English (US)")
        self.assertIsNone(result["caps"])
        self.assertIsNone(result["num"])
        self.assertIsNone(result["scroll"])
        self.assertIs(result["canSwitch"], False)
        self.assertEqual(peer.calls, [])
        # A shorter variant list pads with empty variants.
        payload = devices(keyboard(layout="us,br", variant="intl", index=1,
                                   keymap="Portuguese (Brazil)"))
        result, _ = self.call_read(payload)
        self.assertTrue(result["ok"])
        self.assertEqual((result["layout"], result["variant"]), ("br", ""))
        payload = devices(keyboard(layout="us,br", variant="intl", index=0))
        result, _ = self.call_read(payload)
        self.assertEqual((result["layout"], result["variant"]), ("us", "intl"))

    def test_ambiguous_missing_or_malformed_keyboards_fail(self):
        cases = [
            (devices(keyboard(main=True), keyboard(main=True)), "ambiguous"),
            (devices(keyboard(main=False), keyboard(main=False)), "unavailable"),
            (devices(), "unavailable"),
            ({"keyboards": "none"}, "protocol"),
            ([], "protocol"),
            ({"keyboards": [keyboard(), "row"]}, "protocol"),
            (devices(keyboard(layout=1)), "protocol"),
            (devices(keyboard(variant=None)), "protocol"),
            (devices(keyboard(keymap=["English"])), "protocol"),
            (devices(keyboard(layout="")), "protocol"),
            (devices(keyboard(layout="us,")), "protocol"),
            (devices(keyboard(layout="us," * app.MAX_LAYOUTS)), "protocol"),
        ]
        for payload, expected in cases:
            with self.subTest(expected=expected, payload=payload):
                result, peer = self.call_read(payload)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], expected)
                self.assertEqual(result["backend"], "hyprland")
                self.assertEqual(result["layout"], "")
                self.assertEqual(result["name"], "")
                self.assertIs(result["canSwitch"], False)
                self.assertEqual(peer.calls, [])

    def test_active_layout_index_is_strict_and_bounded(self):
        for index in (-1, 2, 3, 99, True, False, "0", "none", 1.0, None, [0]):
            with self.subTest(index=index):
                result, peer = self.call_read(
                    devices(keyboard(layout="us,br", variant=",intl", index=index)))
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "layout-index")
                self.assertEqual(result["backend"], "hyprland")
                self.assertIsNone(result["caps"])
                self.assertIs(result["canSwitch"], False)
                self.assertEqual(peer.calls, [])

    def test_codes_and_layout_name_are_sanitized_and_bounded(self):
        dirty_name = "  English\t(US)\n\x1b[31m<script>alert(1)</script>\u200b " + "X" * 300
        dirty_layout = " us ,\nbr\x00 "
        dirty_variant = " ,\x00intl "
        payload = devices(keyboard(layout=dirty_layout, variant=dirty_variant,
                                   index=1, keymap=dirty_name))
        result, peer = self.call_read(payload)
        self.assertTrue(result["ok"])
        self.assertEqual(result["layout"], "br")
        self.assertEqual(result["variant"], "intl")
        self.assertRegex(result["layout"], r"^[A-Za-z0-9][A-Za-z0-9_+.-]{0,63}$")
        self.assertRegex(result["variant"], r"^[A-Za-z0-9_+.-]{0,63}$")
        self.assertLessEqual(len(result["name"]), app.MAX_NAME_LEN)
        self.assertEqual(result["name"], result["name"].strip())
        self.assertNotIn("\n", result["name"])
        self.assertNotIn("\t", result["name"])
        self.assertNotIn("\x1b", result["name"])
        self.assertNotIn("<", result["name"])
        self.assertNotIn(">", result["name"])
        self.assertNotIn("\u200b", result["name"])
        self.assertNotIn("Secret Keyboard", json.dumps(result))
        self.assertEqual(peer.calls, [])
        # Oversized code tokens are truncated, never copied unbounded.
        long_code = "us" + "-" * 200
        result, _ = self.call_read(devices(keyboard(layout=long_code, variant="", index=0)))
        self.assertTrue(result["ok"])
        self.assertLessEqual(len(result["layout"]), app.MAX_CODE_LEN)

    def test_connection_query_and_output_limits(self):
        for error in (app.hypr_settings.Problem("secret detail"), OSError("secret"),
                      ValueError("secret")):
            with self.subTest(error=type(error).__name__), \
                    patch.object(app.hypr_settings, "Connection", side_effect=error):
                result = app.run("read", HYPR_ENV)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], "unverified")
                self.assertNotIn("secret", json.dumps(result))
        for error, expected in ((TimeoutError("slow"), "timeout"),
                                (ValueError("malformed json secret"), "ipc"),
                                (OSError("closed secret"), "ipc")):
            peer = FakePeer(query=error)
            with self.subTest(query=expected), \
                    patch.object(app.hypr_settings, "Connection", return_value=peer):
                result = app.run("read", HYPR_ENV)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], expected)
                self.assertNotIn("secret", json.dumps(result))
                self.assertEqual(peer.calls, [])


class HyprlandNext(unittest.TestCase):
    def run_next(self, peer):
        with patch.object(app.hypr_settings, "Connection", return_value=peer) as connect:
            result = app.run("next", HYPR_ENV)
        connect.assert_called_once_with(HYPR_ENV)
        return result

    def test_next_is_refused_for_one_configured_layout_without_ipc_write(self):
        peer = FakePeer(query=devices(keyboard(layout="us", variant="", index=0,
                                               keymap="English (US)")))
        result = self.run_next(peer)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "single-layout")
        self.assertEqual(result["backend"], "hyprland")
        self.assertEqual(result["layout"], "us")
        self.assertEqual(result["name"], "English (US)")
        self.assertIs(result["canSwitch"], False)
        self.assertEqual(peer.calls, [])
        self.assertEqual(peer.queries, ["devices"])

    def test_next_sends_fixed_request_once_and_confirms_change(self):
        payload = devices(
            keyboard(layout="us,br", variant=",intl", index=0, keymap="English (US)"),
            keyboard(main=False, layout="de", index=0, keymap="German"))

        def on_call(message):
            main = next(row for row in payload["keyboards"] if row["main"] is True)
            main["active_layout_index"] = 1
            main["active_keymap"] = "Portuguese (Brazil)"
            return "ok\n"

        peer = FakePeer(query=payload, call=on_call)
        result = self.run_next(peer)
        self.assertEqual(peer.calls, [app.SWITCH_REQUEST])
        self.assertEqual(peer.calls, ["/switchxkblayout main next"])
        self.assertEqual(peer.queries, ["devices", "devices"])
        self.assertEqual(result, {
            "ok": True, "reason": "", "backend": "hyprland", "layout": "br",
            "variant": "intl", "name": "Portuguese (Brazil)", "caps": True,
            "num": False, "scroll": None, "canSwitch": True})

    def test_next_wraps_from_last_to_first(self):
        payload = devices(keyboard(layout="us,br", variant=",intl", index=1,
                                   keymap="Portuguese (Brazil)"))

        def on_call(_):
            main = payload["keyboards"][0]
            main["active_layout_index"] = 0
            main["active_keymap"] = "English (US)"
            return "ok"

        peer = FakePeer(query=payload, call=on_call)
        result = self.run_next(peer)
        self.assertTrue(result["ok"])
        self.assertEqual((result["layout"], result["variant"]), ("us", ""))
        self.assertEqual(result["name"], "English (US)")
        self.assertEqual(peer.calls, [app.SWITCH_REQUEST])

    def test_ack_only_or_unchanged_readback_is_unconfirmed_and_never_resent(self):
        payload = devices(keyboard(layout="us,br", variant=",intl", index=0))
        peer = FakePeer(query=payload, call=lambda _: "ok")
        with patch.object(app.time, "sleep", return_value=None) as sleep:
            result = self.run_next(peer)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "unconfirmed")
        self.assertEqual(result["backend"], "hyprland")
        self.assertEqual(result["layout"], "us")
        self.assertIs(result["canSwitch"], True)
        self.assertEqual(peer.calls, [app.SWITCH_REQUEST])
        self.assertEqual(peer.queries, ["devices"] * (1 + len(app.READBACK_DELAYS)))
        self.assertLessEqual(sleep.call_count, len(app.READBACK_DELAYS))

    def test_readback_must_be_the_same_main_keyboard(self):
        payload = devices(keyboard(layout="us,br", variant=",intl", index=0,
                                   keymap="English (US)"))

        def on_call(_):
            # A different main device appears with a changed index: not confirmation.
            payload["keyboards"] = [keyboard(address="0xother", name="Other Device",
                                             layout="us,br", variant=",intl", index=1,
                                             keymap="Portuguese (Brazil)")]
            return "ok"

        peer = FakePeer(query=payload, call=on_call)
        with patch.object(app.time, "sleep", return_value=None):
            result = self.run_next(peer)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "unconfirmed")
        self.assertEqual(peer.calls, [app.SWITCH_REQUEST])

    def test_readback_ambiguity_fails_without_resending(self):
        base = devices(keyboard(layout="us,br", variant=",intl", index=0,
                                keymap="English (US)"))
        changed = devices(
            keyboard(layout="us,br", variant=",intl", index=1,
                     keymap="Portuguese (Brazil)"),
            keyboard(layout="us,br", variant=",intl", index=1,
                     keymap="Portuguese (Brazil)"))
        state = {"read": 0}

        def on_query(_):
            state["read"] += 1
            return base if state["read"] == 1 else changed

        peer = FakePeer(query=on_query, call=lambda _: "ok")
        with patch.object(app.time, "sleep", return_value=None):
            result = self.run_next(peer)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "ambiguous")
        self.assertEqual(peer.calls, [app.SWITCH_REQUEST])

    def test_transient_readback_error_recovers_without_resending(self):
        payload = devices(keyboard(layout="us,br", variant=",intl", index=0,
                                   keymap="English (US)"))

        def on_call(_):
            main = payload["keyboards"][0]
            main["active_layout_index"] = 1
            main["active_keymap"] = "Portuguese (Brazil)"
            return "ok"

        def on_query(count):
            if count == 2:
                return ValueError("transient")
            return payload

        peer = FakePeer(query=on_query, call=on_call)
        with patch.object(app.time, "sleep", return_value=None):
            result = self.run_next(peer)
        self.assertTrue(result["ok"])
        self.assertEqual(result["layout"], "br")
        self.assertEqual(peer.calls, [app.SWITCH_REQUEST])
        self.assertEqual(peer.queries, ["devices"] * 3)

    def test_rejected_timeout_and_ipc_errors_never_retry_the_mutation(self):
        payload = devices(keyboard(layout="us,br", variant=",intl", index=0))
        cases = [("no device\n", "rejected"), ("invalid arg 2", "rejected"),
                 ("", "rejected"), (None, "rejected"), (b"ok", "rejected"),
                 (TimeoutError("slow"), "timeout"), (OSError("closed"), "ipc"),
                 (ValueError("bad utf8"), "ipc")]
        for reply, expected in cases:
            with self.subTest(reply=reply):
                peer = FakePeer(query=payload, call=lambda _, reply=reply: reply)
                result = self.run_next(peer)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], expected)
                self.assertEqual(result["backend"], "hyprland")
                self.assertEqual(result["layout"], "us")
                self.assertEqual(peer.calls, [app.SWITCH_REQUEST])
                self.assertEqual(peer.queries, ["devices"])

    def test_initial_failure_never_sends(self):
        for query, expected in (
                (TimeoutError("slow"), "timeout"),
                (OSError("closed"), "ipc"),
                (devices(keyboard(main=True, layout="us,br"),
                         keyboard(main=True, layout="us,br")), "ambiguous"),
                (devices(keyboard(layout="us,br", index=5)), "layout-index")):
            with self.subTest(expected=expected):
                peer = FakePeer(query=query)
                result = self.run_next(peer)
                self.assertFalse(result["ok"])
                self.assertEqual(result["reason"], expected)
                self.assertEqual(peer.calls, [])
                self.assertEqual(peer.queries, ["devices"])


class Stream(unittest.TestCase):
    def test_explicit_messages_only_and_one_response_each(self):
        output = io.StringIO()
        with patch("sys.stdout",output), patch.object(app,"run",side_effect=[
                app._result(ok=True, backend="hyprland"),TimeoutError(),app._result(reason="ipc")
        ]) as read:
            self.assertEqual(app.serve(io.BytesIO(b"read\nnext\nread\n"),HYPR_ENV),0)
        self.assertEqual([a.args[0] for a in read.call_args_list],["read","next","read"])
        self.assertEqual([json.loads(s)["reason"] for s in output.getvalue().splitlines()],["","timeout","ipc"])

    def test_bad_data_and_eof_can_never_switch(self):
        for request in (b"",b"next",b"next foo\nnext\n",b"\x00next\n",b"r"*300+b"\nnext\n"):
            with patch("sys.stdout",io.StringIO()), patch.object(app,"run") as read:
                self.assertEqual(app.serve(io.BytesIO(request),HYPR_ENV),1 if request else 0)
                read.assert_not_called()

    def test_nested_mode_never_enters_loop(self):
        with patch("sys.stdout",io.StringIO()) as output, patch.object(app,"run") as read:
            self.assertEqual(app.serve(None,{"MAFU_NESTED":"1"}),1)
            self.assertEqual(json.loads(output.getvalue())["reason"],"blocked")
            read.assert_not_called()


class Cli(unittest.TestCase):
    SCRIPT = Path(__file__).resolve().parents[1] / "keyboard_state.py"
    ENV = {"HOME": "/nonexistent", "PATH": "/usr/bin:/bin",
           "LC_ALL": "C.UTF-8", "MAFU_NESTED": "1"}

    def test_cli_always_emits_one_json_line_and_blocks_nested(self):
        for args, reason in ((["read"], "blocked"), (["next"], "blocked"),
                             (["unknown"], "usage"), ([], "usage"),
                             (["read", "extra"], "usage")):
            with self.subTest(args=args):
                done = subprocess.run(
                    [sys.executable, "-B", str(self.SCRIPT), *args],
                    env=self.ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True, timeout=5, check=False)
                self.assertEqual(done.returncode, 1)
                lines = done.stdout.splitlines(keepends=True)
                self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].endswith("\n"))
                payload = json.loads(lines[0])
                self.assertEqual(list(payload), list(app.RESULT_KEYS))
                self.assertFalse(payload["ok"])
                self.assertEqual(payload["reason"], reason)
                self.assertEqual(payload["backend"], "")
                self.assertIsInstance(payload["layout"], str)
                self.assertIsInstance(payload["variant"], str)
                self.assertIsInstance(payload["name"], str)
                self.assertIsNone(payload["caps"])
                self.assertIsNone(payload["num"])
                self.assertIsNone(payload["scroll"])
                self.assertIs(payload["canSwitch"], False)


if __name__ == "__main__":
    unittest.main()
