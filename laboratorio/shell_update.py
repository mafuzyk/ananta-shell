"""Manual Ananta updates. Only the current installer's code runs during a switch."""
from __future__ import annotations

import errno
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "laboratorio"))
import ananta_state
import binaries
import daily_install as deploy
import user_install

UPSTREAM = "https://github.com/mafuzyk/ananta-shell.git"
RELEASE = ("ananta-hyprland", *deploy.RELEASE_FILES)
CHANNELS = ("stable", "beta", "nightly")
# `stable` is provisional until the project publishes a dedicated stable ref.
CHANNEL_BRANCHES = {"stable": "main", "beta": "beta", "nightly": "nightly"}
DEFAULT_CHANNEL = "stable"
RELEASE_NOTES_FILE = "RELEASE_NOTES.md"
NOTES_LIMIT = 8192
NOTES_READ_LIMIT = 64 * 1024
REMOTE_RELEASE = (*RELEASE, RELEASE_NOTES_FILE)
COMMIT = re.compile("[0-9a-f]{40}")
DIGEST = re.compile("[0-9a-f]{64}")
LABEL = re.compile(r"[0-9][a-zA-Z0-9.+-]{0,63}")


class UpdateError(Exception):
    """A stable code translated by the settings page."""


def _git(folder, *args):
    exe = binaries.resolve("git")
    if not exe:
        raise UpdateError("git")
    # The remote, protocol and revision selection belong to Ananta. In
    # particular, don't inherit URL rewrites, helpers, hooks or a user's index.
    env = {"HOME": str(folder), "PATH": binaries.trusted_path(), "LC_ALL": "C.UTF-8",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_ALLOW_PROTOCOL": "https", "GIT_TERMINAL_PROMPT": "0"}
    if Path("/etc/ssl/certs/ca-certificates.crt").is_file():
        env["GIT_SSL_CAINFO"] = "/etc/ssl/certs/ca-certificates.crt"
    cmd = [exe, "-c", "core.hooksPath=/dev/null", "-c", "http.followRedirects=false",
           "-c", "gc.auto=0", *args]
    with subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, start_new_session=True) as child:
        try:
            output, error = child.communicate(timeout=35)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()
            raise UpdateError("timeout") from None
        if child.returncode:
            if args and args[0] == "ls-remote" and child.returncode == 2 and not error:
                raise UpdateError("nochannel")
            raise UpdateError("network")
        return output


def _validate_channel(channel):
    if not isinstance(channel, str) or channel not in CHANNELS:
        raise UpdateError("invalid")
    return channel


def _check_channel_dir(path, create):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not create:
            return False
        try:
            path.mkdir(mode=0o700)
            info = path.lstat()
        except OSError as error:
            raise UpdateError("local") from error
    except OSError as error:
        raise UpdateError("local") from error
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022):
        raise UpdateError("invalid")
    return info


def _channel_dir(env, create=False):
    base = ananta_state.state_home(env)
    if not base.is_absolute() or base != base.resolve():
        raise UpdateError("invalid")
    try:
        if create:
            base.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as error:
        raise UpdateError("local") from error
    base_info = _check_channel_dir(base, create)
    if base_info is None:
        return None
    directory = base / "ananta"
    if directory != directory.resolve():
        raise UpdateError("invalid")
    directory_info = _check_channel_dir(directory, create)
    if directory_info is None:
        return None
    if create:
        for path, info in ((base, base_info), (directory, directory_info)):
            if stat.S_IMODE(info.st_mode) != 0o700:
                try:
                    path.chmod(0o700)
                except OSError as error:
                    raise UpdateError("local") from error
    return directory


def _channel_path(env, create=False):
    directory = _channel_dir(env, create=create)
    return None if directory is None else directory / "update-channel"


def _read_channel(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return DEFAULT_CHANNEL
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.EMLINK):
            raise UpdateError("invalid") from error
        raise UpdateError("local") from error
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
                info.st_nlink != 1 or info.st_size > 32 or stat.S_IMODE(info.st_mode) != 0o600):
            raise UpdateError("invalid")
        raw = os.read(fd, 33)
    except OSError as error:
        raise UpdateError("local") from error
    finally:
        os.close(fd)
    if len(raw) > 32:
        raise UpdateError("invalid")
    if raw.endswith(b"\n"):
        raw = raw[:-1]
    try:
        value = raw.decode("ascii")
    except UnicodeDecodeError as error:
        raise UpdateError("invalid") from error
    return _validate_channel(value)


def _channel(env):
    path = _channel_path(env)
    return DEFAULT_CHANNEL if path is None else _read_channel(path)


def _write_channel(env, channel):
    path = _channel_path(env, create=True)
    if path is None:
        raise UpdateError("local")
    if os.path.lexists(path):
        _read_channel(path)
    fd, temporary = tempfile.mkstemp(prefix=".update-channel-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write((channel + "\n").encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError as error:
        raise UpdateError("local") from error
    finally:
        Path(temporary).unlink(missing_ok=True)


def _set_channel(env, expected_state, channel):
    _validate_channel(channel)
    with deploy._storage_lock(env):
        _base, _versions, key = user_install.installation(env)
        if key != expected_state:
            raise UpdateError("changed")
        _write_channel(env, channel)


def _label(data):
    value = data.decode("ascii").strip()
    if not LABEL.fullmatch(value):
        raise UpdateError("invalid")
    return value


def _manifest(data):
    """Only regular files from the same runtime subset as daily_install.payload."""
    result = {}
    for entry in data.rstrip(b"\0").split(b"\0"):
        spec, _, raw = entry.partition(b"\t")
        name = raw.decode("utf-8")
        parts = name.split("/")
        if parts[0] == "laboratorio" and (deploy.SKIP.intersection(parts[1:]) or name.endswith(".pyc")):
            continue
        mode, kind, oid = spec.decode("ascii").split(" ")
        if (name not in RELEASE and name != RELEASE_NOTES_FILE and not name.startswith("laboratorio/") or
                any(not s or s.startswith(".") for s in parts) or
                any(c in name for c in "\\\n\r\t") or name in result or
                kind != "blob" or mode not in ("100644", "100755") or
                name == RELEASE_NOTES_FILE and mode != "100644" or
                name == "ananta-hyprland" and mode != "100755" or not COMMIT.fullmatch(oid)):
            raise UpdateError("invalid")
        if name == RELEASE_NOTES_FILE:
            continue
        result[name] = oid
    if not set(RELEASE).issubset(result) or "laboratorio/shell.qml" not in result:
        raise UpdateError("invalid")
    return result


def _blobs(folder):
    # Match Git's object IDs without requiring a .git directory in a release.
    # These IDs compare content. TLS and Git verify the downloaded objects.
    result = {}
    for relative, path in deploy.payload(folder):
        data = path.read_bytes()
        header = f"blob {len(data)}\0".encode()
        result[relative.as_posix()] = hashlib.sha1(header + data, usedforsecurity=False).hexdigest()
    return result


def _notes(folder):
    try:
        size = int(_git(folder, "cat-file", "-s", f"HEAD:{RELEASE_NOTES_FILE}").strip())
    except (ValueError, OverflowError) as error:
        raise UpdateError("invalid") from error
    if size < 0 or size > NOTES_READ_LIMIT:
        raise UpdateError("invalid")
    data = _git(folder, "show", f"HEAD:{RELEASE_NOTES_FILE}")
    if len(data) != size:
        raise UpdateError("invalid")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise UpdateError("invalid") from error
    text = "".join(char for char in text if char in "\t\n\r" or
                   unicodedata.category(char) not in {"Cc", "Cf"})
    raw = text.encode("utf-8")
    truncated = len(raw) > NOTES_LIMIT
    return raw[:NOTES_LIMIT].decode("utf-8", errors="ignore"), truncated


def _remote(folder, expected="", channel=DEFAULT_CHANNEL):
    _validate_channel(channel)
    branch = CHANNEL_BRANCHES[channel]
    refs = _git(folder, "ls-remote", "--exit-code", "--heads", UPSTREAM,
                f"refs/heads/{branch}")
    if not any(line.split(b"\t")[-1] == f"refs/heads/{branch}".encode()
               for line in refs.splitlines()):
        raise UpdateError("nochannel")
    _git(folder, "clone", "--quiet", "--no-checkout", "--depth=1", "--no-tags",
         "--filter=blob:none", "--single-branch", "--branch", branch, UPSTREAM, ".")
    commit = _git(folder, "rev-parse", "--verify", "HEAD").decode("ascii").strip()
    if not COMMIT.fullmatch(commit):
        raise UpdateError("invalid")
    if expected and expected != commit:
        raise UpdateError("changed")
    tree = _git(folder, "ls-tree", "-rz", "HEAD", "--", *REMOTE_RELEASE, "laboratorio")
    files = _manifest(tree)
    label = _label(_git(folder, "show", "HEAD:VERSION"))
    notes, notes_truncated = (_notes(folder) if any(
        entry.partition(b"\t")[2] == RELEASE_NOTES_FILE.encode()
        for entry in tree.split(b"\0")) else ("", False))
    if expected:
        # A sparse batch avoids fetching the demo video or doing a request per file.
        _git(folder, "sparse-checkout", "set", "--no-cone", *("/" + path for path in RELEASE),
             "/laboratorio/", "!/laboratorio/tests/")
        _git(folder, "checkout", "--quiet", "--detach", "HEAD")
        if _blobs(folder) != files:
            raise UpdateError("invalid")
    return commit, label, files, notes, notes_truncated


def _version(folder):
    return _label((folder / "VERSION").read_bytes()) if (folder / "VERSION").exists() else ""


def _info(env):
    base, versions, key = user_install.installation(env)
    installed = versions[-1] if versions else ""
    target = base / "releases" / installed if installed else ROOT
    if installed:
        deploy.checked_folder(target)
        if deploy.version(target) != installed:
            raise UpdateError("local")
    try:
        pin = deploy.login_pin(env)
    except (deploy.Conflict, OSError):
        # A custom login setup does not prevent updating the local launcher.
        pin = "unknown"
    previous = versions[-2] if len(versions) > 1 else ""
    return target, dict(ok=True, key=key, installed=installed, version=_version(target),
                        running=deploy.version(ROOT), runningVersion=_version(ROOT),
                        previous=previous, pin=pin, channel=_channel(env))


def request(args, env):
    if (os.getuid() == 0 or any(k in env for k in
            ("MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET", "ANANTA_LAB_PIN"))):
        raise UpdateError("unavailable")
    # The system Jay bundle is installed and verified as a unit. A per-user
    # Hyprland launcher cannot replace that copy.
    if (not (ROOT / "ananta-hyprland").exists() and (ROOT / "bin/jay").is_file()
            and (ROOT / "SHA256SUMS").is_file()):
        raise UpdateError("managed")
    if not args or (args[0], len(args)) not in {
            ("info", 1), ("check", 1), ("apply", 3), ("apply", 4), ("rollback", 2),
            ("pin", 3), ("channel", 3)}:
        raise UpdateError("invalid")
    action = args[0]
    if action == "channel":
        _validate_channel(args[2])
    target, info = _info(env)
    if action == "info":
        return info
    if action != "check" and args[1] != info["key"]:
        raise UpdateError("changed")
    if action == "pin":
        if not DIGEST.fullmatch(args[2]) or args[2] != info["pin"] or not info["installed"]:
            raise UpdateError("changed")
        user_install.pin_installed(env, args[1], args[2])
    elif action == "rollback":
        if not info["previous"]:
            raise UpdateError("changed")
        user_install.install("reverter", env, expected_state=args[1], sync_pin=False)
    elif action == "channel":
        _set_channel(env, args[1], args[2])
    else:
        if action == "apply" and (not COMMIT.fullmatch(args[2]) or
                                   len(args) == 4 and args[3] not in CHANNELS):
            raise UpdateError("invalid")
        channel = args[3] if action == "apply" and len(args) == 4 else info["channel"]
        with tempfile.TemporaryDirectory(prefix="ananta-update-") as tmp:
            source = Path(tmp).resolve()
            commit, version, files, notes, notes_truncated = _remote(
                source, args[2] if action == "apply" else "", channel)
            different = files != _blobs(target)
            if action == "check":
                return dict(info, revision=commit, remoteVersion=version, different=different,
                            notes=notes, notesTruncated=notes_truncated)
            if not different and info["installed"]:
                raise UpdateError("changed")
            command = "atualizar" if info["installed"] else "instalar"
            user_install.install(command, env, source, expected_state=args[1])
            return dict(_info(env)[1], notes=notes, notesTruncated=notes_truncated)
    return _info(env)[1]


def main(argv):
    os.umask(0o077)
    try:
        reply = request(argv, os.environ)
    except UpdateError as error:
        reply = dict(ok=False, reason=str(error))
    except (OSError, ValueError, KeyError, deploy.Conflict):
        reply = dict(ok=False, reason="local")
    print(json.dumps(reply, separators=(",", ":")))
    return 0 if reply["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
