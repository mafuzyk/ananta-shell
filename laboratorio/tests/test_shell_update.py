"""Exercise the GUI update protocol without a network, login, or real home."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import daily_install as deploy
import shell_update as update
import user_install


class ShellUpdates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "isolated user"
        self.home.mkdir(mode=0o700)
        self.env = dict(HOME=str(self.home), XDG_DATA_HOME=str(self.home / "data"))
        self.config = self.home / ".config"
        self.bin = self.home / ".local/bin/ananta-hyprland"
        self.current = self.tmp / "running"
        self.release = self.tmp / "candidate"
        self.sha = "c" * 40
        self.branch_sha = {"main": self.sha, "beta": "d" * 40, "nightly": "e" * 40}
        self.cloned_branch = "main"
        for root in (self.current, self.release):
            for name in (*update.RELEASE, "laboratorio/shell.qml", "laboratorio/daily_session.py",
                         "laboratorio/daily_logind.py", "laboratorio/daily_install.py",
                         "laboratorio/daily_lock.py", "laboratorio/icons/ananta.png"):
                dest = root / name
                dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                dest.write_text("0.1.0-beta.1\n" if name == "VERSION" else name)
                dest.chmod(0o700 if name == "ananta-hyprland" else 0o600)
        # Different builds of the same version must be distinguishable.
        (self.release / "laboratorio/shell.qml").write_text("new layout")
        self.old = deploy.version(self.current)
        self.new = deploy.version(self.release)
        root = patch.object(update, "ROOT", self.current)
        root.start()
        self.addCleanup(root.stop)
        # Simulate the Git protocol, not the parser, the installer or its lock.
        git = patch.object(update, "_git", side_effect=self.git)
        self.calls = git.start()
        self.addCleanup(git.stop)

    def git(self, folder, *args):
        if args[0] == "clone":
            self.assertIn("--filter=blob:none", args)
            self.assertEqual(args[-2], "https://github.com/mafuzyk/ananta-shell.git")
            self.cloned_branch = args[args.index("--branch") + 1]
            return b""
        if args[0] == "ls-remote":
            branch = args[-1].rsplit("/", 1)[-1]
            return (self.branch_sha[branch] + "\t" + args[-1] + "\n").encode()
        if args[0] == "rev-parse":
            return (self.branch_sha[self.cloned_branch] + "\n").encode()
        if args[0] == "ls-tree":
            return self.manifest()
        if args[0] == "cat-file":
            notes = self.release / "RELEASE_NOTES.md"
            return f"{notes.stat().st_size}\n".encode()
        if args[0] == "show":
            if args[1] == "HEAD:VERSION":
                return (self.release / "VERSION").read_bytes()
            if args[1] == "HEAD:RELEASE_NOTES.md":
                notes = self.release / "RELEASE_NOTES.md"
                if notes.exists():
                    return notes.read_bytes()
                raise update.UpdateError("network")
            self.fail(args)
        if args[0] == "sparse-checkout":
            self.assertIn("!/laboratorio/tests/", args)
            return b""
        if args[0] == "checkout":
            shutil.copytree(self.release, folder, dirs_exist_ok=True)
            return b""
        self.fail(args)

    def manifest(self):
        result = b""
        for name, sha in update._blobs(self.release).items():
            mode = "100755" if name == "ananta-hyprland" else "100644"
            result += f"{mode} blob {sha}\t{name}\0".encode()
        notes = self.release / "RELEASE_NOTES.md"
        if notes.exists():
            data = notes.read_bytes()
            digest = __import__("hashlib").sha1(
                f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
            result += f"100644 blob {digest}\tRELEASE_NOTES.md\0".encode()
        return result

    def ask(self, *args):
        return update.request(list(args), self.env)

    def install(self):
        user_install.install("instalar", self.env, self.current)
        return self.ask("info")

    def upgrade(self):
        offer = self.ask("check")
        return self.ask("apply", offer["key"], offer["revision"])

    def test_open_settings_and_check_are_read_only(self):
        info = self.ask("info")
        self.assertEqual(info["running"], self.old)
        self.assertEqual(info["channel"], update.DEFAULT_CHANNEL)
        self.calls.assert_not_called()
        offer = self.ask("check")
        self.assertTrue(offer["different"])
        self.assertEqual((offer["channel"], offer["notes"], offer["notesTruncated"]),
                         ("stable", "", False))
        self.assertEqual(offer["installed"], "")
        self.assertEqual(offer["remoteVersion"], offer["runningVersion"])
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual([call.args[1] for call in self.calls.call_args_list],
                         ["ls-remote", "clone", "rev-parse", "ls-tree", "show"])
        self.assertFalse(self.calls.call_args.args[0].exists())

    def test_default_and_named_channels_select_the_mapped_branch(self):
        expected = {
            "stable": "main",
            "beta": "beta",
            "nightly": "nightly",
        }
        for channel, branch in expected.items():
            with self.subTest(channel=channel), tempfile.TemporaryDirectory() as raw:
                if channel == update.DEFAULT_CHANNEL:
                    update._remote(Path(raw))
                else:
                    update._remote(Path(raw), channel=channel)
                clone = next(call for call in self.calls.call_args_list
                             if call.args[1] == "clone")
                self.assertEqual(clone.args[2], "--quiet")
                self.assertEqual(clone.args[clone.args.index("--branch") + 1], branch)
            self.calls.reset_mock()

    def test_missing_channel_branch_is_not_a_network_error(self):
        def missing_branch(folder, *args):
            if args[0] == "ls-remote":
                raise update.UpdateError("nochannel")
            self.fail(args)

        with patch.object(update, "_git", side_effect=missing_branch), self.assertRaisesRegex(
                update.UpdateError, "nochannel"):
            update._remote(self.tmp / "missing", channel="beta")

        with patch.object(update, "_git", return_value=b"") as git, self.assertRaisesRegex(
                update.UpdateError, "nochannel"):
            update._remote(self.tmp / "missing", channel="beta")
        git.assert_called_once()

    def test_channel_persists_atomically_under_installation_lock(self):
        info = self.install()
        with patch.object(update.deploy, "_storage_lock", wraps=deploy._storage_lock) as lock:
            selected = self.ask("channel", info["key"], "beta")
        path = self.home / ".local/state/ananta/update-channel"
        lock.assert_called_once()
        self.assertEqual(selected["channel"], "beta")
        self.assertEqual(path.read_bytes(), b"beta\n")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

    def test_channel_reads_0755_state_dirs_and_tightens_them_on_write(self):
        base = self.home / "state"
        base.mkdir(mode=0o755)
        base.chmod(0o755)
        env = dict(self.env, XDG_STATE_HOME=str(base))
        self.assertEqual(update._channel(env), update.DEFAULT_CHANNEL)
        self.assertEqual(stat.S_IMODE(base.stat().st_mode), 0o755)

        directory = base / "ananta"
        directory.mkdir(mode=0o755)
        directory.chmod(0o755)
        self.assertEqual(update._channel(env), update.DEFAULT_CHANNEL)
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o755)

        update._write_channel(env, "beta")
        self.assertEqual(stat.S_IMODE(base.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        self.assertEqual(update._channel(env), "beta")

    def test_channel_rejects_group_or_other_writable_state_dirs(self):
        for mode in (0o775, 0o777):
            with self.subTest(base=oct(mode)):
                base = self.home / f"state-{mode:o}"
                base.mkdir(mode=mode)
                base.chmod(mode)
                with self.assertRaisesRegex(update.UpdateError, "invalid"):
                    update._channel(dict(self.env, XDG_STATE_HOME=str(base)))
            with self.subTest(directory=oct(mode)):
                base = self.home / f"state-child-{mode:o}"
                base.mkdir(mode=0o755)
                base.chmod(0o755)
                directory = base / "ananta"
                directory.mkdir(mode=mode)
                directory.chmod(mode)
                with self.assertRaisesRegex(update.UpdateError, "invalid"):
                    update._write_channel(dict(self.env, XDG_STATE_HOME=str(base)), "beta")
                self.assertEqual(stat.S_IMODE(base.stat().st_mode), 0o755)

    def test_channel_rejects_bad_key_value_and_symlink_without_network(self):
        info = self.install()
        for args in (("channel", "0" * 64, "beta"), ("channel", info["key"], "preview")):
            with self.subTest(args=args), self.assertRaises(update.UpdateError):
                self.ask(*args)
        path = self.home / ".local/state/ananta/update-channel"
        target = self.tmp / "channel-target"
        target.write_text("nightly\n")
        path.parent.mkdir(mode=0o700, parents=True)
        path.symlink_to(target)
        self.calls.reset_mock()
        with self.assertRaises(update.UpdateError):
            self.ask("channel", info["key"], "beta")
        self.assertEqual(target.read_text(), "nightly\n")
        self.calls.assert_not_called()

    def test_channel_rejects_wrong_owner_and_invalid_contents(self):
        info = self.install()
        self.ask("channel", info["key"], "beta")
        path = self.home / ".local/state/ananta/update-channel"
        original_fstat = os.fstat
        def wrong_file_owner(fd):
            info = original_fstat(fd)
            return SimpleNamespace(st_uid=os.getuid() + 1, st_mode=info.st_mode,
                                   st_nlink=info.st_nlink, st_size=info.st_size)
        with patch.object(update.os, "fstat", wrong_file_owner):
            with self.assertRaisesRegex(update.UpdateError, "invalid"):
                update._channel(self.env)
        path.write_bytes(b"preview\n")
        with self.assertRaisesRegex(update.UpdateError, "invalid"):
            update._channel(self.env)

    def test_channel_reader_uses_nofollow_nonblocking_and_bounded_read(self):
        info = self.install()
        self.ask("channel", info["key"], "beta")
        real_open = os.open
        real_read = os.read
        opened_flags = []
        read_sizes = []

        def checked_open(path, flags, *args, **kwargs):
            opened_flags.append(flags)
            return real_open(path, flags, *args, **kwargs)

        def bounded_read(fd, size):
            read_sizes.append(size)
            return real_read(fd, size)

        with (patch.object(update.os, "open", side_effect=checked_open),
              patch.object(update.os, "read", side_effect=bounded_read)):
            self.assertEqual(update._channel(self.env), "beta")
        required = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        self.assertEqual(opened_flags[0] & required, required)
        self.assertEqual(read_sizes, [33])

    def test_relative_state_home_is_rejected(self):
        with self.assertRaisesRegex(update.UpdateError, "invalid"):
            update._channel(dict(self.env, XDG_STATE_HOME="relative-state"))

    def test_release_notes_are_safe_limited_and_optional(self):
        raw = b"<b>release</b>\n\x00\x1b[31m"

        def git(_folder, *args):
            return str(len(raw)).encode() if args[0] == "cat-file" else raw

        with patch.object(update, "_git", side_effect=git):
            self.assertEqual(update._notes(self.tmp), ("<b>release</b>\n[31m", False))
        with patch.object(update, "_git", side_effect=update.UpdateError("network")):
            with self.assertRaisesRegex(update.UpdateError, "network"):
                update._notes(self.tmp)

        def notes_git(raw):
            return lambda _folder, *args: str(len(raw)).encode() if args[0] == "cat-file" else raw

        exact = b"x" * update.NOTES_LIMIT
        with patch.object(update, "_git", side_effect=notes_git(exact)):
            self.assertEqual(update._notes(self.tmp), (exact.decode(), False))
        over_limit = b"x" * (update.NOTES_LIMIT + 1)
        with patch.object(update, "_git", side_effect=notes_git(over_limit)):
            text, truncated = update._notes(self.tmp)
            self.assertEqual(len(text.encode()), update.NOTES_LIMIT)
            self.assertTrue(truncated)

        boundary = b"x" * (update.NOTES_LIMIT - 1) + "é".encode()
        with patch.object(update, "_git", side_effect=notes_git(boundary)):
            text, truncated = update._notes(self.tmp)
            self.assertEqual(text, "x" * (update.NOTES_LIMIT - 1))
            self.assertTrue(truncated)
        with patch.object(update, "_git", side_effect=notes_git(b"\xff")):
            with self.assertRaisesRegex(update.UpdateError, "invalid"):
                update._notes(self.tmp)

    def test_release_notes_blob_size_is_checked_before_show(self):
        with patch.object(update, "_git", return_value=b"65537\n") as git:
            with self.assertRaises(update.UpdateError):
                update._notes(self.tmp)

        self.assertEqual(git.call_args_list[0].args[1:],
                         ("cat-file", "-s", "HEAD:RELEASE_NOTES.md"))
        self.assertEqual(len(git.call_args_list), 1)

    def test_release_notes_file_is_short_bilingual_utf8_text(self):
        notes = Path(__file__).resolve().parents[2] / update.RELEASE_NOTES_FILE
        raw = notes.read_bytes()
        text = raw.decode("utf-8")
        self.assertLessEqual(len(raw), update.NOTES_LIMIT)
        self.assertIn("## Português", text)
        self.assertIn("## English", text)
        self.assertTrue(all(char in "\t\n\r" or unicodedata.category(char) not in {"Cc", "Cf"}
                            for char in text))

    def test_check_returns_notes_and_apply_uses_offer_channel(self):
        (self.release / update.RELEASE_NOTES_FILE).write_text("<release> Beta\n")
        with patch.object(update, "_channel", return_value="beta"):
            offer = self.ask("check")
        self.assertEqual((offer["channel"], offer["notes"], offer["notesTruncated"]),
                         ("beta", "<release> Beta\n", False))
        installed = self.ask("apply", offer["key"], offer["revision"], offer["channel"])
        self.assertFalse(installed["notesTruncated"])
        clone = next(call for call in self.calls.call_args_list
                     if call.args[1] == "clone")
        self.assertEqual(clone.args[clone.args.index("--branch") + 1], "beta")
        self.assertEqual(installed["installed"], deploy.version(self.release))

    def test_check_and_apply_report_sanitized_notes_truncation(self):
        (self.release / update.RELEASE_NOTES_FILE).write_bytes(
            b"x" * (update.NOTES_LIMIT + 1)
        )
        offer = self.ask("check")
        self.assertTrue(offer["notesTruncated"])
        self.assertEqual(len(offer["notes"].encode()), update.NOTES_LIMIT)

        installed = self.ask("apply", offer["key"], offer["revision"])
        self.assertTrue(installed["notesTruncated"])
        self.assertEqual(len(installed["notes"].encode()), update.NOTES_LIMIT)

    def test_notes_do_not_make_identical_code_different(self):
        self.assertNotIn(update.RELEASE_NOTES_FILE, deploy.RELEASE_FILES)
        shutil.copyfile(self.release / "laboratorio/shell.qml", self.current / "laboratorio/shell.qml")
        (self.current / "RELEASE_NOTES.md").write_text("old notes")
        (self.release / "RELEASE_NOTES.md").write_text("new notes")
        self.assertFalse(self.ask("check")["different"])

    def test_first_install_does_not_modify_checkout_or_autostart(self):
        fresh = self.upgrade()
        self.assertEqual(fresh["installed"], self.new)
        self.assertEqual(fresh["running"], self.old)
        self.assertEqual(self.bin.resolve().parent.name, self.new)
        self.assertFalse(self.config.exists())
        self.assertEqual(fresh["pin"], "")
        self.assertFalse(self.ask("check")["different"])
        with self.assertRaisesRegex(update.UpdateError, "changed"):
            self.upgrade()
        self.assertEqual(self.ask("info")["previous"], "")

    def test_docs_only_and_test_changes_are_current(self):
        self.install()
        self.release = self.current
        (self.release / "README.md").write_text("new docs")
        tests = self.release / "laboratorio/tests"
        tests.mkdir()
        (tests / "test.py").write_text("sample")
        self.assertFalse(self.ask("check")["different"])
        entry = b"100644 blob " + self.sha.encode() + b"\tlaboratorio/tests/test.py\0"
        self.assertEqual(update._manifest(self.manifest() + entry), update._blobs(self.current))

    def test_install_then_offline_rollback_keeps_user_state(self):
        self.install()
        profile = self.home / ".local/state/ananta/daily/shell.json"
        profile.parent.mkdir(parents=True)
        profile.write_bytes(b"private")
        fresh = self.upgrade()
        self.assertEqual((fresh["installed"], fresh["previous"]), (self.new, self.old))
        self.calls.reset_mock()
        reverted = self.ask("rollback", fresh["key"])
        self.calls.assert_not_called()
        self.assertEqual((reverted["installed"], reverted["previous"]), (self.old, self.new))
        self.assertEqual(profile.read_bytes(), b"private")
        self.assertEqual(self.bin.resolve().parent.name, self.old)

    def test_changed_upstream_or_local_version_cancels_confirmation(self):
        old = self.install()
        offer = self.ask("check")
        self.sha = "d" * 40
        self.branch_sha["main"] = self.sha
        with self.assertRaisesRegex(update.UpdateError, "changed"):
            self.ask("apply", offer["key"], offer["revision"])
        self.assertEqual(self.ask("info"), old)
        user_install.install("atualizar", self.env, self.release)
        with self.assertRaisesRegex(update.UpdateError, "changed"):
            self.ask("rollback", old["key"])
        with self.assertRaises(deploy.Conflict):
            user_install.install("reverter", self.env, expected_state=old["key"])
        self.assertEqual(self.ask("info")["installed"], self.new)

    def test_damaged_installation_and_shortcut_are_preserved(self):
        self.install()
        path = self.home / "data/applications/ananta-hyprland.desktop"
        path.write_text("custom")
        with self.assertRaises(deploy.Conflict):
            self.upgrade()
        self.assertEqual(path.read_text(), "custom")
        self.assertEqual(self.bin.resolve().parent.name, self.old)
        (self.bin.resolve().parent / "VERSION").write_text("9")
        with self.assertRaisesRegex(update.UpdateError, "local"):
            self.ask("check")

    def test_invalid_source_paths_modes_metadata_and_checkout(self):
        raw = self.manifest()
        for extra in ("120000 blob @\tlaboratorio/link", "160000 commit @\tlaboratorio/mod",
                      "100644 blob @\tlaboratorio/../file", "100644 blob @\tlaboratorio/.hidden",
                      "100644 blob @\t/tmp/file", "100644 blob @\tVERSION"):
            with self.subTest(extra=extra), self.assertRaises(update.UpdateError):
                update._manifest(raw + extra.replace("@", self.sha).encode() + b"\0")
        with self.assertRaises(update.UpdateError):
            update._manifest(raw.replace(b"100755", b"100644"))
        (self.release / "VERSION").write_text("<tag>")
        with self.assertRaisesRegex(update.UpdateError, "invalid"):
            self.ask("check")
        (self.release / "VERSION").write_text("2.0")
        original = self.git
        def changed(folder, *args):
            data = original(folder, *args)
            if args[0] == "checkout":
                (folder / "laboratorio/shell.qml").write_text("unexpected")
            return data
        self.calls.side_effect = changed
        with self.assertRaisesRegex(update.UpdateError, "invalid"):
            self.upgrade()
        self.assertFalse(self.bin.exists())

    def test_system_jay_bundle_cannot_install_a_user_launcher(self):
        (self.current / "ananta-hyprland").unlink()
        (self.current / "bin").mkdir()
        (self.current / "bin/jay").touch()
        (self.current / "SHA256SUMS").touch()
        for args in (("info",), ("check",), ("apply", "a" * 64, self.sha)):
            with self.assertRaisesRegex(update.UpdateError, "managed"):
                self.ask(*args)
        self.calls.assert_not_called()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_invalid_inputs_previews_and_missing_git(self):
        for key in ("ANANTA_GUEST", "MAFU_NESTED", "ANANTA_LAB_PIN", "WAYLAND_SOCKET"):
            with self.assertRaisesRegex(update.UpdateError, "unavailable"):
                update.request(["check"], dict(self.env, **{key: "1"}))
        for args in ((), ("check", "url"), ("apply",), ("pin", "0", "3"),
                     ("apply", self.ask("info")["key"], "--branch=other")):
            with self.assertRaises(update.UpdateError):
                self.ask(*args)
        self.calls.assert_not_called()
        with patch.object(update.binaries, "resolve", return_value=None), self.assertRaisesRegex(update.UpdateError, "git"):
            real_git(self.tmp, "clone")

    def test_git_ignores_host_overrides_credentials_and_hooks(self):
        with (patch.dict(os.environ, {"GIT_DIR":"/private", "GIT_ASKPASS":"never", "SSH_AUTH_SOCK":"/user"}),
             patch.object(update.binaries, "resolve", return_value="/usr/bin/git"),
             patch.object(subprocess, "Popen") as popen):
            child = popen.return_value.__enter__.return_value
            child.communicate.return_value = (b"OK", None)
            child.returncode = 0
            self.assertEqual(real_git(self.tmp, "clone"), b"OK")
            args = popen.call_args
            env = args.kwargs["env"]
            self.assertEqual(env["GIT_ALLOW_PROTOCOL"], "https")
            self.assertEqual(env["HOME"], str(self.tmp))
            self.assertEqual(env["GIT_CONFIG_GLOBAL"], "/dev/null")
            self.assertFalse({"GIT_DIR", "GIT_ASKPASS", "SSH_AUTH_SOCK"} & env.keys())
            self.assertIn("core.hooksPath=/dev/null", args.args[0])
            self.assertIn("http.followRedirects=false", args.args[0])
            child.returncode = 128
            with self.assertRaisesRegex(update.UpdateError, "network"):
                real_git(self.tmp, "clone")

    def test_git_classifies_ls_remote_exit_two_only_without_stderr_as_nochannel(self):
        for code, stderr, reason in ((2, b"", "nochannel"), (2, b"fatal: offline", "network"),
                                     (128, b"fatal: offline", "network")):
            with self.subTest(code=code, stderr=stderr), \
                    patch.object(update.binaries, "resolve", return_value="/usr/bin/git"), \
                    patch.object(subprocess, "Popen") as popen:
                child = popen.return_value.__enter__.return_value
                child.communicate.return_value = (b"", stderr)
                child.returncode = code
                with self.assertRaisesRegex(update.UpdateError, reason):
                    real_git(self.tmp, "ls-remote", "--exit-code", "--heads", "upstream",
                             "refs/heads/beta")

    def test_managed_login_roundtrip_never_changes_binds_or_activation(self):
        self.install()
        conf = self.config / "hypr/hyprland.conf"
        conf.parent.mkdir(mode=0o700, parents=True)
        conf.write_text("# local\nbind = SUPER, T, exec, terminal\n")
        deploy.enable_standalone(self.env, self.current, self.old, hardware=True)
        before = conf.read_bytes()
        unit = deploy.systemd_unit_target(self.env)
        self.assertFalse(unit.activation.exists())
        fresh = self.upgrade()
        self.assertEqual(fresh["pin"], self.old)
        pinned = self.ask("pin", fresh["key"], self.old)
        self.assertEqual(pinned["pin"], self.new)
        self.assertIn(b" _session --brilho\n", unit.path.read_bytes())
        self.assertFalse(unit.activation.exists())
        self.assertEqual(conf.read_bytes(), before)
        reverted = self.ask("rollback", fresh["key"])
        self.assertEqual(reverted["pin"], self.new)
        self.ask("pin", reverted["key"], self.new)
        self.assertEqual(conf.read_bytes(), before)
        self.assertEqual(deploy.login_pin(self.env), self.old)

    def test_managed_lua_login_roundtrip_never_changes_binds_or_activation(self):
        self.install()
        lua = self.config / "hypr/hyprland.lua"
        lua.parent.mkdir(mode=0o700, parents=True)
        lua.write_text("-- local\nhl.bind(\"SUPER + T\", hl.dsp.exec_cmd(\"kitty\"))\n")
        self.assertEqual(
            deploy.enable_standalone(self.env, self.current, self.old, hardware=True),
            "hyprland.lua",
        )
        before = lua.read_bytes()
        self.assertIn(deploy.HYPRLAND_LUA_BLOCK_START, before)
        unit = deploy.systemd_unit_target(self.env)
        self.assertFalse(os.path.lexists(unit.activation))
        fresh = self.upgrade()
        self.assertEqual(fresh["pin"], self.old)
        pinned = self.ask("pin", fresh["key"], self.old)
        self.assertEqual(pinned["pin"], self.new)
        self.assertIn(f"/releases/{self.new}/ananta-hyprland".encode(), unit.path.read_bytes())
        self.assertIn(b" _session --brilho\n", unit.path.read_bytes())
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertEqual(lua.read_bytes(), before)
        reverted = self.ask("rollback", fresh["key"])
        self.assertEqual(reverted["pin"], self.new)
        self.ask("pin", reverted["key"], self.new)
        self.assertIn(f"/releases/{self.old}/ananta-hyprland".encode(), unit.path.read_bytes())
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertEqual(lua.read_bytes(), before)
        self.assertEqual(deploy.login_pin(self.env), self.old)

    def test_systemd_only_pin_survives_new_config_and_rejects_edits(self):
        self.install()
        deploy.enable_standalone(self.env, self.current, self.old)
        unit = deploy.systemd_unit_target(self.env)
        self.assertTrue(unit.activation.is_symlink())
        link = unit.activation.lstat()
        conf = self.config / "hypr/hyprland.conf"
        conf.parent.mkdir(mode=0o700)
        conf.write_text("# new independent config")
        fresh = self.upgrade()
        self.ask("pin", fresh["key"], self.old)
        self.assertTrue(os.path.samestat(link, unit.activation.lstat()))
        self.assertNotIn(b"--brilho", unit.path.read_bytes())
        self.assertEqual(conf.read_text(), "# new independent config")
        with self.assertRaisesRegex(update.UpdateError, "changed"):
            self.ask("pin", fresh["key"], self.old)
        edited = unit.path.read_bytes() + b"# other changes\n"
        unit.path.write_bytes(edited)
        self.assertEqual(self.ask("info")["pin"], "unknown")
        with self.assertRaises(deploy.Conflict):
            user_install.pin_installed(self.env, fresh["key"], self.new)
        self.assertEqual(unit.path.read_bytes(), edited)

    def test_legacy_pin_only_replaces_its_digest_and_rejects_other_mode(self):
        self.install()
        path = self.config / "hypr/hyprland/execs.lua"
        path.parent.mkdir(mode=0o700, parents=True)
        path.write_bytes(b"-- mine\n" + deploy.ORIGINAL + b"\n")
        deploy.enable(self.env, self.current, self.old, hardware=True)
        original = path.read_bytes()
        fresh = self.upgrade()
        self.assertEqual(path.read_bytes(), original)
        self.ask("pin", fresh["key"], self.old)
        changed = original.replace(self.old.encode(), self.new.encode())
        self.assertEqual(path.read_bytes(), changed)
        unit = deploy.systemd_unit_target(self.env)
        unit.path.parent.mkdir(mode=0o700, parents=True)
        unit.path.write_bytes(unit.render(self.bin.resolve().parent))
        self.assertEqual(self.ask("info")["pin"], "unknown")
        with self.assertRaises(deploy.Conflict):
            user_install.pin_installed(self.env, fresh["key"], self.new)
        self.assertEqual(path.read_bytes(), changed)


real_git = update._git

if __name__ == "__main__":
    unittest.main()
