"""Manual Ananta updates. Only the current installer's code runs during a switch."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "laboratorio"))
import binaries
import daily_install as deploy
import user_install

UPSTREAM = "https://github.com/mafuzyk/ananta-shell.git"
RELEASE = ("ananta-hyprland", *deploy.RELEASE_FILES)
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
                          stderr=subprocess.DEVNULL, start_new_session=True) as child:
        try:
            output, _ = child.communicate(timeout=35)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()
            raise UpdateError("timeout") from None
        if child.returncode:
            raise UpdateError("network")
        return output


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
        if (name not in RELEASE and not name.startswith("laboratorio/") or
                any(not s or s.startswith(".") for s in parts) or
                any(c in name for c in "\\\n\r\t") or name in result or
                kind != "blob" or mode not in ("100644", "100755") or
                name == "ananta-hyprland" and mode != "100755" or not COMMIT.fullmatch(oid)):
            raise UpdateError("invalid")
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


def _remote(folder, expected=""):
    _git(folder, "clone", "--quiet", "--no-checkout", "--depth=1", "--no-tags",
         "--filter=blob:none", "--single-branch", "--branch=main", UPSTREAM, ".")
    commit = _git(folder, "rev-parse", "--verify", "HEAD").decode("ascii").strip()
    if not COMMIT.fullmatch(commit):
        raise UpdateError("invalid")
    if expected and expected != commit:
        raise UpdateError("changed")
    files = _manifest(_git(folder, "ls-tree", "-rz", "HEAD", "--", *RELEASE, "laboratorio"))
    label = _label(_git(folder, "show", "HEAD:VERSION"))
    if expected:
        # A sparse batch avoids fetching the demo video or doing a request per file.
        _git(folder, "sparse-checkout", "set", "--no-cone", *("/" + path for path in RELEASE),
             "/laboratorio/", "!/laboratorio/tests/")
        _git(folder, "checkout", "--quiet", "--detach", "HEAD")
        if _blobs(folder) != files:
            raise UpdateError("invalid")
    return commit, label, files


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
                        previous=previous, pin=pin)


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
            ("info", 1), ("check", 1), ("apply", 3), ("rollback", 2), ("pin", 3)}:
        raise UpdateError("invalid")
    action = args[0]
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
    else:
        if action == "apply" and not COMMIT.fullmatch(args[2]):
            raise UpdateError("invalid")
        with tempfile.TemporaryDirectory(prefix="ananta-update-") as tmp:
            source = Path(tmp).resolve()
            commit, version, files = _remote(source, args[2] if action == "apply" else "")
            different = files != _blobs(target)
            if action == "check":
                return dict(info, revision=commit, remoteVersion=version, different=different)
            if not different and info["installed"]:
                raise UpdateError("changed")
            command = "atualizar" if info["installed"] else "instalar"
            user_install.install(command, env, source, expected_state=args[1])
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
