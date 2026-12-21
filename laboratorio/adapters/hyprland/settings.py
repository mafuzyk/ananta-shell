"""Reversible Hyprland settings for an explicitly selected Ananta desktop.

The read-only compositor projection never uses this channel. Changes are
compiled from the installed schema and applied to the verified peer. The
user's Lua configuration is neither read nor written here.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import socket
import stat
import struct
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import session_identity
import hypr_motion
from hypr_bindings import Problem, combination, validate_custom
from hypr_values import (DISPLAY, FIELDS, GRADIENT, INVALID, UNSET_INPUT, Snapshot,
                         gradient_literal, matugen_border_literals, monitor_script,
                         valid_hex, valid_output, validate)

UNVERIFIED = "Os ajustes exigem uma sessão Hyprland verificada."
INCOMPATIBLE = "O editor requer Hyprland com configuração Lua."
STALE = "Os ajustes mudaram fora da Ananta. Recarregue antes de salvar."
DECLINED = "Imagem anterior restaurada."
REVERTED = "O Hyprland recusou a alteração. Os valores anteriores foram restaurados."
INCOMPLETE = "Não foi possível confirmar a restauração. Recarregue os ajustes."
UNSAVED = "Não foi possível salvar o perfil do Hyprland."
BAD_FILE = "O perfil do Hyprland não é válido. O arquivo foi preservado."
NO_BACKUP = "Não há cópia para restaurar neste monitor."
FAILED = "O Hyprland não respondeu como esperado."
NO_CHANGES = "Nenhuma alteração pendente."
BUSY = "Há outra alteração em andamento."
LIMIT = 1_048_576


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


class Connection:
    def __init__(self, env):
        if (env.get("ANANTA_DESKTOP") != "1" or env.get("ANANTA_SESSION_BACKEND") != "hyprland"
                or env.get("ANANTA_SESSION_ROLE") not in ("lab", "attached") or
                "WAYLAND_SOCKET" in env or env.get("JAY_SHELL_SESSION")):
            raise Problem(UNVERIFIED)
        watched = []
        result = session_identity.identify(env, watch=watched.append)
        if not result["identityValid"] or result["backend"] != "hyprland":
            raise Problem(UNVERIFIED)
        display, self.pid, events, self.request = watched
        self.peers = {p: p.lstat() for p in (display, events, self.request)}
        self.session = [self.pid, *(v.st_ino for v in self.peers.values())]

    def call(self, message):
        # Do not delegate selection to hyprctl (which can discover other
        # instances). Pin the connected socket itself before sending any bytes.
        data = message.encode()
        if len(data) > 48*1024 or any(c in data for c in (b"\0", b"\r", b"\n")):
            raise Problem(INVALID)
        with socket.socket(socket.AF_UNIX) as channel:
            channel.settimeout(1.5)
            channel.connect(str(self.request))
            peer = struct.unpack("3i", channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if peer[:2] != (self.pid, os.getuid()) or any(
                    not os.path.samestat(info, path.lstat()) for path, info in self.peers.items()):
                raise Problem(UNVERIFIED)
            channel.sendall(data)
            channel.shutdown(socket.SHUT_WR)
            result = bytearray()
            while part := channel.recv(65536):
                result.extend(part)
                if len(result) > LIMIT:
                    raise Problem(FAILED)
            return result.decode("utf-8")

    def query(self, name):
        return json.loads(self.call("j/" + name))

    def apply(self, script):
        if script and self.call("/eval " + script).strip() != "ok":
            raise Problem(FAILED)

    def snapshot(self, connector):
        return Snapshot(self.query("descriptions"), self.query("monitors"),
                        self.query("binds"), connector, animations=self.query("animations"))


EMPTY = {"version": 1, "overrides": {}, "undo": None}
_DOC_BASE = set(EMPTY)
_DOC_ALLOWED = _DOC_BASE | {"customShortcuts", "matugenBorders"}
_UNDO_BASE = {"connector", "before", "after", "previous", "keyboard"}
_UNDO_CUSTOM = {"beforeCustom", "afterCustom"}
_MB_KEYS = frozenset({"beforeActive", "beforeInactive", "appliedActive", "appliedInactive"})
MOTION = "ananta_motion_preset"


def validated_matugen_borders(value):
    if not isinstance(value, dict) or set(value) != _MB_KEYS:
        raise Problem(BAD_FILE)
    if any(not isinstance(v, str) or not GRADIENT.fullmatch(v) for v in value.values()):
        raise Problem(BAD_FILE)
    return value


def validated_animations(leaves):
    if not isinstance(leaves, dict) or set(leaves) != set(hypr_motion.MANAGED_LEAVES):
        raise Problem(BAD_FILE)
    try:
        hypr_motion.render_restore_lua(leaves)
    except (ValueError, OverflowError) as error:
        raise Problem(BAD_FILE) from error
    return leaves


def _custom_tokens(key_map):
    return {cid: combination(cid, key)[1] for cid, key in key_map.items()}


def _custom_item_tokens(items):
    return {item["id"]: combination(item["id"], item["key"])[1] for item in items}


def read_file(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return EMPTY
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
            info.st_size > 65536 or info.st_mode & 0o022):
        raise Problem(BAD_FILE)
    try:
        with open(path, "rb", opener=lambda p, f: os.open(p, f | os.O_NOFOLLOW | os.O_NONBLOCK)) as stream:
            doc = json.loads(stream.read(65537))
        if (not isinstance(doc, dict) or not _DOC_BASE <= set(doc) <= _DOC_ALLOWED or
                type(doc["version"]) != int or doc["version"] != 1):
            raise Problem(BAD_FILE)
        validate(doc["overrides"])
        if DISPLAY & doc["overrides"].keys() or any(doc["overrides"].get(k) == "default" for k in UNSET_INPUT):
            raise Problem(BAD_FILE)
        if "customShortcuts" in doc:
            custom = validate_custom(doc["customShortcuts"])
            if not custom:
                raise Problem(BAD_FILE)
            doc["customShortcuts"] = custom
        if "matugenBorders" in doc:
            validated_matugen_borders(doc["matugenBorders"])
        if doc["undo"] is not None:
            backup = doc["undo"]
            if (not isinstance(backup, dict) or
                    not _UNDO_BASE <= set(backup) <= (_UNDO_BASE | _UNDO_CUSTOM | {"animations"}) or
                    not valid_output(backup["connector"])):
                raise Problem(BAD_FILE)
            custom_keys_in_undo = set(backup) & _UNDO_CUSTOM
            if custom_keys_in_undo and custom_keys_in_undo != _UNDO_CUSTOM:
                raise Problem(BAD_FILE)
            if custom_keys_in_undo:
                backup["beforeCustom"] = validate_custom(backup["beforeCustom"])
                backup["afterCustom"] = validate_custom(backup["afterCustom"])
            for key in ("before", "after", "previous"):
                validate(backup[key])
                if any(backup[key].get(k) == "default" for k in UNSET_INPUT):
                    raise Problem(BAD_FILE)
            if backup["after"].keys() != backup["before"].keys() or DISPLAY & backup["previous"].keys():
                raise Problem(BAD_FILE)
            if "animations" in backup:
                validated_animations(backup["animations"])
        return doc
    except (TypeError, ValueError, KeyError, RecursionError) as err:
        raise Problem(BAD_FILE) from err


def store_file(path, data):
    file, tmp = tempfile.mkstemp(dir=path.parent, prefix=".hyprland-")
    try:
        with os.fdopen(file, "w") as stream:
            json.dump(data, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextmanager
def exclusive(env):
    state = Path(env.get("XDG_STATE_HOME") or Path(env["HOME"]) / ".local/state")
    runtime = Path(env["XDG_RUNTIME_DIR"])
    if not state.is_absolute() or state.resolve() != state:
        raise Problem(UNSAVED)
    with os.fdopen(os.open(runtime/"ananta-hyprland.lock", os.O_CREAT | os.O_RDWR |
                          os.O_NOFOLLOW | os.O_NONBLOCK, 0o600), "r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as err:
            raise Problem(BUSY) from err
        folder = state/"ananta"
        if folder.is_symlink() or (folder.exists() and (not folder.is_dir() or
                folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o022)):
            raise Problem(UNSAVED)
        if env.get("ANANTA_DAILY") == "1" and env.get("ANANTA_SESSION_ROLE") == "attached":
            folder = folder / "daily"
            if folder.is_symlink() or (folder.exists() and (not folder.is_dir() or
                    folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o022)):
                raise Problem(UNSAVED)
        yield folder/"hyprland.json"


def confirmation():
    print('{"confirm":true}', flush=True)
    ready, _, _ = select.select([sys.stdin], [], [], 15)
    return bool(ready) and os.read(0, 32) == b"keep\n"


def set_display(peer, before, edits):
    peer.apply(monitor_script(before.output, edits))
    end = time.monotonic()+1.6
    while time.monotonic() < end:
        time.sleep(.06)
        for output in peer.query("monitors"):
            if output["name"] == before.output["name"] and not output.get("disabled") and all(
                    output[k] == v for k, v in {
                        "scale": edits.get("monitor_scale", before.output["scale"]),
                        "transform": edits.get("monitor_transform", before.output["transform"]),
                        "x": before.output["x"], "y": before.output["y"],
                    }.items()):
                return
    raise Problem(FAILED)


def transaction(peer, start, changes, commit, confirm=confirmation, keyboard=None,
                custom_before=None, custom_after=None, animations=None):
    # Validate all stages before the first write. A Lua call may have partially
    # succeeded even when it returns an error, so verify and compensate on error.
    connector = start.output["name"]
    if changes.get(MOTION) == "custom":
        validated_animations(animations)
    config = start.config(changes, keyboard, original_animations=animations)
    bindings = start.bindings.script(changes, custom_before=custom_before, custom_after=custom_after)
    screen = DISPLAY & changes.keys()
    if screen:
        monitor_script(start.output, changes)
    old = start.subset(changes)
    inverse = start.config(old, start.keyboard, original_animations=start.animations)
    recovery = []
    sent = False
    errors = (OSError, ValueError, KeyError, TypeError, RuntimeError, IndexError, AttributeError, OverflowError)

    def recovery_snapshot():
        # Retry a transient read once, never replay a write or bypass peer checks.
        try:
            return peer.snapshot(connector)
        except (TimeoutError, ConnectionError, json.JSONDecodeError):
            return peer.snapshot(connector)

    def restore_bindings():
        revert = recovery_snapshot().bindings.script(
            old,
            custom_before=custom_after if custom_after is not None else None,
            custom_after=custom_before if custom_after is not None else None,
        )
        if revert:
            peer.apply(revert)

    def matches(view, wanted, script, expected_custom=None):
        # The visible RGB/layout omits alpha, other stops, angle and keyboard model.
        custom_ok = (expected_custom is None or
                     _custom_tokens(view.bindings.custom_keys) == _custom_item_tokens(expected_custom))
        return (custom_ok and all(view.values.get(k) == v for k, v in wanted.items()) and
                (not script or view.config(wanted, view.keyboard,
                                           original_animations=view.animations) == script))

    try:
        if screen:
            recovery.append(lambda: set_display(peer, start, old))
            set_display(peer, start, changes)
            if not confirm():
                raise Problem(DECLINED)
            # Only the requested display edits may differ during the prompt.
            after = peer.snapshot(connector)
            values, *hidden = start.signature()
            if after.signature() != (values | {k: changes[k] for k in screen}, *hidden):
                raise Problem(STALE)
            bindings = after.bindings.script(changes, custom_before=custom_before, custom_after=custom_after)
        sent = True
        if config:
            recovery.append(lambda: peer.apply(inverse))
            peer.apply(config)
        if bindings:
            recovery.append(restore_bindings)
            peer.apply(bindings)
        result = peer.snapshot(connector)
        if not matches(result, changes, config, custom_after if custom_after is not None else None):
            raise Problem(FAILED)
        commit()
        return result
    except errors as original:
        # A failed display revert or unavailable bind list must not skip config.
        failed = None
        for restore in recovery:
            try:
                restore()
            except errors as error:
                failed = error
        if failed is not None:
            raise Problem(INCOMPLETE) from failed
        try:
            expected = old if sent else {k: old[k] for k in screen}
            expected_custom = custom_before if (sent and custom_after is not None) else None
            restored = matches(recovery_snapshot(), expected, inverse if sent else "", expected_custom)
        except errors as error:
            raise Problem(INCOMPLETE) from error
        if not restored:
            raise Problem(INCOMPLETE)
        if isinstance(original, Problem) and str(original) != FAILED:
            raise
        raise Problem(REVERTED) from original


def trial_path(env):
    # This private directory lives for one supervisor, across UI restarts.
    # An ordinary attached session and the editor have no journal.
    if env.get("ANANTA_DAILY")!="1" or env.get("ANANTA_SESSION_ROLE")!="attached":
        return None
    endpoint=Path(env.get("ANANTA_DAILY_EVENTS",""))
    parent=endpoint.parent
    runtime=Path(env["XDG_RUNTIME_DIR"])
    if (not endpoint.is_absolute() or endpoint.resolve()!=endpoint or endpoint.name!="events"
            or parent.parent!=runtime or not parent.name.startswith("ananta-daily-")
            or not endpoint.is_socket() or endpoint.stat().st_uid!=os.getuid()
            or parent.stat().st_uid!=os.getuid() or stat.S_IMODE(parent.stat().st_mode)!=0o700):
        raise Problem(UNVERIFIED)
    return parent/"trial.json"


def read_trial(journal):
    try:
        info=journal.lstat()
    except FileNotFoundError:
        return {}
    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
            or info.st_mode & 0o077 or info.st_size>65536):
        raise Problem(BAD_FILE)
    try:
        with open(journal,"rb",opener=lambda p,f: os.open(p,f|os.O_NOFOLLOW|os.O_NONBLOCK)) as stream:
            rows=json.loads(stream.read(65537))
        if not isinstance(rows,dict):
            raise Problem(BAD_FILE)
        for key,row in rows.items():
            if (key not in FIELDS or key in DISPLAY or FIELDS[key]["kind"]=="key"
                    or not isinstance(row,dict) or set(row) - {"animations"}!={"value","keyboard","expected"}
                    or not isinstance(row["expected"],str) or len(row["expected"])!=64):
                raise Problem(BAD_FILE)
            validate({key:row["value"]})
            if key == MOTION and row["value"] == "custom":
                validated_animations(row.get("animations"))
            elif "animations" in row:
                raise Problem(BAD_FILE)
        return rows
    except (KeyError,TypeError,ValueError,RecursionError) as error:
        raise Problem(BAD_FILE) from error


def matches_trial(snap,key,entry):
    return (key in snap.values and
            digest(snap.config(snap.subset([key]),snap.keyboard,snap.animations))==entry["expected"])


def remember_trial(snap,edits,keyboard,previous,animations=None):
    # Fingerprint the canonical result, including all color stops, angle and
    # keyboard model. No Lua or raw IPC reply is ever saved or replayed.
    updated=previous.copy()
    for key,value in edits.items():
        if key in DISPLAY or FIELDS[key]["kind"]=="key":
            continue
        before=previous.get(key)
        if before is None or not matches_trial(snap,key,before):
            before={"value":snap.values[key],"keyboard":snap.keyboard if key=="keyboard_layout" else None}
            if key == MOTION and before["value"] == "custom":
                before["animations"] = validated_animations(snap.animations)
        final=digest(snap.config({key:value},keyboard,animations))
        if digest(snap.config({key:before["value"]},before["keyboard"],before.get("animations")))==final:
            updated.pop(key,None)
        else:
            updated[key]=dict(before,expected=final)
    return updated


def restore_trial(peer,journal):
    """Restore only our own unchanged, non-display runtime edits.

    Monitor changes require interactive confirmation. Shortcuts are handled
    separately via their original Lua objects. Keep saved preferences intact.
    """
    previous=read_trial(journal)
    if not previous:
        return set()
    connector=next((m["name"] for m in peer.query("monitors")
                    if not m.get("disabled") and valid_output(m.get("name"))),None)
    if not connector:
        raise Problem(UNVERIFIED)
    snap=peer.snapshot(connector)
    changes={k:r["value"] for k,r in previous.items() if matches_trial(snap,k,r)}
    if changes:
        keyboard=previous["keyboard_layout"]["keyboard"] if "keyboard_layout" in changes else None
        transaction(peer,snap,changes,lambda:None,keyboard=keyboard,
                    animations=previous.get(MOTION, {}).get("animations"))
    journal.unlink()
    return set(changes)


def edit(peer, path, payload, confirm=confirmation, *, journal=None):
    op, connector = payload["op"], payload["connector"]
    if peer.query("status").get("configProvider") != "lua":
        raise Problem(INCOMPATIBLE)
    doc = read_file(path)
    snap = peer.snapshot(connector)

    def revision():
        return digest([peer.session, snap.signature(), doc])

    def revertible():
        undo = doc["undo"]
        if not undo or not (undo["connector"] == connector or not DISPLAY & undo["after"].keys()):
            return False
        if not all(snap.values.get(k) == v for k, v in undo["after"].items()):
            return False
        if "afterCustom" in undo:
            return (_custom_item_tokens(doc.get("customShortcuts", [])) == _custom_item_tokens(undo["afterCustom"]) and
                    _custom_tokens(snap.bindings.custom_keys) == _custom_item_tokens(undo["afterCustom"]))
        return True

    if op == "sync_borders":
        errors = (OSError, ValueError, KeyError, TypeError, RuntimeError,
                  IndexError, AttributeError, OverflowError)

        def save_future(future):
            if read_file(path) != doc:
                raise Problem(STALE)
            try:
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                store_file(path, future)
            except OSError as error:
                raise Problem(UNSAVED) from error

        def apply_borders(script, inverse, cur_a, cur_i, future_for):
            nonlocal snap, doc
            try:
                peer.apply(script)
                after = peer.snapshot(connector)
                future = future_for(after)
                save_future(future)
            except errors as original:
                if isinstance(original, Problem) and str(original) == STALE:
                    # A different client now owns the borders. Do not undo its edit.
                    raise
                failed = None
                try:
                    peer.apply(inverse)
                    restored = peer.snapshot(connector)
                    if (restored.raw.get("general:col.active_border") != cur_a or
                            restored.raw.get("general:col.inactive_border") != cur_i):
                        failed = Problem(INCOMPLETE)
                except errors as error:
                    failed = error
                if failed is not None:
                    raise Problem(INCOMPLETE) from failed
                if isinstance(original, Problem) and str(original) != FAILED:
                    raise
                raise Problem(REVERTED) from original
            snap, doc = after, future

        def borders_response(**extra):
            return dict(ok=True, revision=revision(), backup=revertible(), exists=True,
                        values=snap.values, serviceKeys=snap.bindings.service_keys(),
                        customShortcuts=doc.get("customShortcuts", []), **extra)

        if journal is not None:
            return borders_response(skipped="temporary")
        mb = doc.get("matugenBorders")
        if payload.get("disable") is True:
            if not mb:
                return borders_response()
            cur_a = snap.raw.get("general:col.active_border")
            cur_i = snap.raw.get("general:col.inactive_border")
            future = {k: v for k, v in doc.items() if k != "matugenBorders"}
            if cur_a != mb["appliedActive"] or cur_i != mb["appliedInactive"]:
                save_future(future)
                doc = future
                return borders_response(skipped="external")
            script = ('hl.config({["general.col.active_border"]='
                      + gradient_literal(mb["beforeActive"])
                      + ',["general.col.inactive_border"]='
                      + gradient_literal(mb["beforeInactive"]) + '})')
            inverse = ('hl.config({["general.col.active_border"]='
                       + gradient_literal(cur_a)
                       + ',["general.col.inactive_border"]='
                       + gradient_literal(cur_i) + '})')

            def restore_future(after):
                if (after.raw.get("general:col.active_border") != mb["beforeActive"] or
                        after.raw.get("general:col.inactive_border") != mb["beforeInactive"]):
                    raise Problem(STALE)
                return future
            apply_borders(script, inverse, cur_a, cur_i, restore_future)
            return borders_response()

        active = payload.get("active")
        secondary = payload.get("secondary")
        inactive = payload.get("inactive")
        if not (valid_hex(active) and valid_hex(secondary) and valid_hex(inactive)):
            raise Problem(INVALID)
        full_gradient = payload.get("fullGradient", True)
        if type(full_gradient) is not bool:
            raise Problem(INVALID)
        cur_a = snap.raw.get("general:col.active_border")
        cur_i = snap.raw.get("general:col.inactive_border")
        if mb:
            if cur_a != mb["appliedActive"] or cur_i != mb["appliedInactive"]:
                return borders_response(skipped="external")
            before_a, before_i = mb["beforeActive"], mb["beforeInactive"]
        else:
            before_a, before_i = cur_a, cur_i
        act_lit, inact_lit = matugen_border_literals(
            before_a, before_i, active, secondary, inactive, full_gradient=full_gradient)
        script = ('hl.config({["general.col.active_border"]=' + act_lit
                  + ',["general.col.inactive_border"]=' + inact_lit + '})')
        inverse = ('hl.config({["general.col.active_border"]='
                   + gradient_literal(cur_a)
                   + ',["general.col.inactive_border"]='
                   + gradient_literal(cur_i) + '})')

        def matugen_future(after):
            after_a = after.raw.get("general:col.active_border")
            after_i = after.raw.get("general:col.inactive_border")
            if gradient_literal(after_a) != act_lit or gradient_literal(after_i) != inact_lit:
                raise Problem(STALE)
            return dict(doc, matugenBorders={
                "beforeActive": before_a, "beforeInactive": before_i,
                "appliedActive": after_a, "appliedInactive": after_i})
        apply_borders(script, inverse, cur_a, cur_i, matugen_future)
        return borders_response()

    if op in ("save", "undo") and payload.get("revision") != revision():
        raise Problem(STALE)
    edits, future, keyboard = {}, doc, None
    animations = None
    custom_before = list(doc.get("customShortcuts", []))
    custom_after = None
    if op == "save":
        values = payload.get("values")
        validate(values)
        if values.keys() != snap.values.keys():
            raise Problem(INVALID)
        edits = {k: v for k, v in values.items() if snap.values[k] != v}
        if edits.get(MOTION) == "custom":
            raise Problem(INVALID)
        requested_custom = (validate_custom(payload["customShortcuts"])
                            if "customShortcuts" in payload else custom_before)
        custom_changed = requested_custom != custom_before
        if not edits and not custom_changed:
            raise Problem(NO_CHANGES)
        saved = dict(doc["overrides"])
        for k, v in edits.items():
            if k in DISPLAY:
                continue  # Output modes always require confirmation, never replay them unattended.
            if v == "":
                saved.pop(k, None)
            else:
                saved[k] = v
        undo_doc = dict(connector=connector,
            previous=doc["overrides"], before=snap.subset(edits), after=edits,
            keyboard=snap.keyboard if "keyboard_layout" in edits else None)
        if undo_doc["before"].get(MOTION) == "custom":
            undo_doc["animations"] = validated_animations(snap.animations)
        if custom_changed:
            undo_doc["beforeCustom"] = custom_before
            undo_doc["afterCustom"] = requested_custom
            custom_after = requested_custom
        future = dict(version=1, overrides=saved, undo=undo_doc)
        if requested_custom:
            future["customShortcuts"] = requested_custom
        if "matugenBorders" in doc and not ({"theme_focused_border_color", "theme_border_color"} & edits.keys()):
            future["matugenBorders"] = doc["matugenBorders"]
    elif op == "undo":
        if not revertible():
            raise Problem(NO_BACKUP)
        undo = doc["undo"]
        edits, keyboard = undo["before"], undo["keyboard"]
        animations = undo.get("animations")
        future = dict(version=1, overrides=undo["previous"], undo=None)
        if "beforeCustom" in undo:
            custom_after = undo["beforeCustom"]
            if custom_after:
                future["customShortcuts"] = custom_after
        elif custom_before:
            future["customShortcuts"] = custom_before
        if "matugenBorders" in doc and not ({"theme_focused_border_color", "theme_border_color"} & edits.keys()):
            future["matugenBorders"] = doc["matugenBorders"]
    elif op == "restore":
        # Only keys that a user actually saved in this desktop's private file.
        # A removed option is not replaced with a new default.
        edits = {k: v for k, v in doc["overrides"].items()
                 if k in snap.values and snap.values[k] != v
                 and not (k in UNSET_INPUT and snap.values[k] == "default")}
        if custom_before and _custom_tokens(snap.bindings.custom_keys) != _custom_item_tokens(custom_before):
            custom_after = custom_before
        if "matugenBorders" in doc and {"theme_focused_border_color", "theme_border_color"} & edits.keys():
            future = {k: v for k, v in doc.items() if k != "matugenBorders"}
    elif op != "read":
        raise Problem(INVALID)

    if edits or custom_after is not None:
        previous=read_trial(journal) if journal else {}
        updated=remember_trial(snap,edits,keyboard,previous,animations) if journal else {}
        def commit():
            if future is not doc and read_file(path) != doc:
                raise Problem(STALE)
            marked=False
            try:
                if updated!=previous:
                    store_file(journal,updated)
                    marked=True
                if future is not doc:
                    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    store_file(path, future)
            except OSError as error:
                if marked:
                    store_file(journal,previous)
                raise Problem(UNSAVED) from error
        snap = transaction(peer, snap, edits, commit, confirm, keyboard,
                           custom_before=custom_before, custom_after=custom_after, animations=animations)
        doc = future
    return dict(ok=True, revision=revision(), backup=revertible(), exists=True, values=snap.values,
                serviceKeys=snap.bindings.service_keys(),
                customShortcuts=doc.get("customShortcuts", []))


def main():
    if len(sys.argv) != 2 or len(sys.argv[1]) > 65536:
        raise Problem(INVALID)
    payload = json.loads(sys.argv[1])
    if not isinstance(payload, dict) or payload.get("op") not in ("save", "read", "undo", "restore", "sync_borders") or \
            not valid_output(payload.get("connector")):
        raise Problem(INVALID)
    os.umask(0o077)
    peer = Connection(os.environ)
    with exclusive(os.environ) as path:
        journal = trial_path(os.environ)
        # Standalone also has an events socket, but no temporary handoff to restore.
        if payload['op'] == 'sync_borders' and os.environ.get('ANANTA_DAILY_STANDALONE') == '1':
            journal = None
        return edit(peer, path, payload, journal=journal)


if __name__ == "__main__":
    try:
        response = main()
    except Problem as error:
        response = {"ok": False, "error": str(error)}
    except (ValueError, TypeError, OverflowError, OSError, KeyError, IndexError, AttributeError, RuntimeError):
        response = {"ok": False, "error": FAILED}
    print(json.dumps(response, ensure_ascii=False, separators=(",", ":")), flush=True)
    sys.exit(0 if response["ok"] else 1)
