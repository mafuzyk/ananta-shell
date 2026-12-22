"""Rehearse end4 startup edits only in synthetic home and configuration trees."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import daily_install as deploy

THEME_ENV = {
    "QT_QPA_PLATFORMTHEME": "kde",
    "KDE_SESSION_VERSION": "6",
    "XDG_MENU_PREFIX": "plasma-",
    "QT_QPA_PLATFORM": "wayland;xcb",
}


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"home com espaço"
        self.env={"HOME":str(self.root)}
        theme_patch = patch.object(deploy, "_detect_theme_env", return_value={})
        theme_patch.start()
        self.addCleanup(theme_patch.stop)
        self.file=self.root/".config/hypr/hyprland/execs.lua"
        self.file.parent.mkdir(parents=True)
        self.original=(b'-- do not change\nhl.on("hyprland.start", function ()\n'
                       b'    hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; exec qs -n -c end4-pC")\nend)\n')
        self.file.write_bytes(self.original)
        self.file.chmod(0o640)
        self.source=self.root/"sample"
        lab=self.source/"laboratorio"
        lab.mkdir(parents=True)
        for name in ("shell.qml","daily_session.py","daily_logind.py","daily_install.py","daily_lock.py"):
            (lab/name).write_text("stub")
        (self.source/"ananta-hyprland").write_text("#!/bin/sh\nexit 1\n")
        (self.source/"ananta-hyprland").chmod(0o700)
        (lab/"tests").mkdir()
        (lab/"tests/test").touch()
        (lab/"__pycache__").mkdir()
        (lab/"__pycache__/tmp.pyc").touch()
        self.version=deploy.version(self.source)

    def install(self,hardware=False):
        return deploy.enable(self.env,self.source,self.version,hardware)

    def test_roundtrip_preserves_kwallet_and_fallback(self):
        release=self.install()
        modified=self.file.read_bytes()
        self.assertIn(b"timeout 6s /usr/lib/kf6/pam_kwallet_init;",modified)
        self.assertIn(b" _login || exec qs -n -c end4-pC",modified)
        self.assertEqual(modified.count(self.version.encode()),1)
        self.assertNotIn(b"--brilho",modified)
        self.assertEqual(release.name,self.version)
        self.assertEqual(deploy.version(release),self.version)
        self.assertTrue(os.access(release/"ananta-hyprland",os.X_OK))
        for name in ("tests","__pycache__"):
            self.assertFalse((release/"laboratorio"/name).exists())
        self.assertEqual(self.file.stat().st_mode&0o777,0o640)
        self.assertEqual(self.install(),release)
        self.assertEqual(self.file.read_bytes(),modified)
        self.assertTrue(deploy.disable(self.env))
        self.assertEqual(self.file.read_bytes(),self.original)
        self.assertFalse(deploy.disable(self.env))

    def test_hardware_flag_matches_verified_trial(self):
        self.install(True)
        self.assertEqual(self.file.read_bytes().count(b"--brilho"),1)
        deploy.disable(self.env)
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_preserves_later_edits_elsewhere(self):
        self.install()
        self.file.write_bytes(self.file.read_bytes()+b"-- new shortcuts\n")
        deploy.disable(self.env)
        self.assertEqual(self.file.read_bytes(),self.original+b"-- new shortcuts\n")

    def test_rejects_damaged_release_and_different_source(self):
        release=self.install()
        deploy.disable(self.env)
        (release/"laboratorio/shell.qml").write_text("changed")
        with self.assertRaises(deploy.Conflict): self.install()
        (self.source/"laboratorio/shell.qml").write_text("changed too")
        with self.assertRaises(deploy.Conflict): self.install()
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_never_guesses_ambiguous_or_foreign_startup(self):
        for doc in (b"-- "+self.original.replace(b"\n    hl.",b"\n--  hl."),self.original*2,
                    self.original.replace(b"end4-pC",b"other"),b""):
            with self.subTest(config=doc):
                self.file.write_bytes(doc)
                with self.assertRaises(deploy.Conflict): self.install()
                self.assertEqual(self.file.read_bytes(),doc)

    def test_rejects_indirect_file_both_directions(self):
        self.install()
        other=self.file.with_name("other.lua")
        self.file.rename(other)
        self.file.symlink_to(other)
        before=other.read_bytes()
        with self.assertRaises(deploy.Conflict): self.install()
        with self.assertRaises(deploy.Conflict): deploy.disable(self.env)
        self.assertEqual(other.read_bytes(),before)

    def test_changed_own_line_is_never_silently_replaced(self):
        self.install()
        new=self.file.read_bytes().replace(b" _login ",b" _different ")
        self.file.write_bytes(new)
        with self.assertRaises(deploy.Conflict): deploy.disable(self.env)
        self.assertEqual(self.file.read_bytes(),new)

    def test_refuses_overlay_on_foreign_file_or_untrusted_payload(self):
        (self.source/"laboratorio/bad.qml").symlink_to(self.file)
        with self.assertRaises(deploy.Conflict): self.install()
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_artwork_generator_must_be_inside_the_release(self):
        (self.root/"entardecer.cjs").write_text("outside")
        (self.source/"arte").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(deploy.Conflict):
            deploy.version(self.source)

    def test_xdg_config_home_and_different_home(self):
        conf=self.root/"configs"
        (self.root/".config").rename(conf)
        self.file=conf/"hypr/hyprland/execs.lua"
        self.env["XDG_CONFIG_HOME"]=str(conf)
        self.install()
        deploy.disable(self.env)
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_no_partial_overwrite_on_io_error(self):
        with patch.object(deploy.os,"replace",side_effect=OSError):
            with self.assertRaises(OSError): self.install()
        self.assertEqual(self.file.read_bytes(),self.original)
        self.assertEqual(os.listdir(self.file.parent),["execs.lua"])

    def test_legacy_enable_rejects_systemd_standalone_but_allows_legacy_update(self):
        conf=deploy.hyprland_conf_target(self.env)
        target=deploy.systemd_unit_target(self.env)
        self.assertFalse(conf.path.exists())
        self.assertFalse(deploy.enable_standalone(self.env,self.source,self.version))
        unit_before=target.path.read_bytes()
        with self.assertRaises(deploy.Conflict):
            self.install()
        self.assertEqual(self.file.read_bytes(),self.original)
        self.assertEqual(target.path.read_bytes(),unit_before)
        self.assertTrue(target.activation.samefile(target.path))
        # Same standalone mode update remains allowed.
        deploy.enable_standalone(self.env,self.source,self.version,hardware=True)
        self.assertIn(f'ExecStart="{self.root}/.local/share/ananta/hyprland/releases/{self.version}/ananta-hyprland" _session --brilho\n',
                      target.path.read_text())
        self.assertTrue(target.activation.samefile(target.path))
        deploy.disable_standalone(self.env)
        # Legacy updates in place after standalone is removed.
        self.install()
        self.install(True)
        content=self.file.read_bytes()
        self.assertEqual(content.count(b" _login"),1)
        self.assertIn(b" --brilho",content)

    def test_legacy_enable_rejects_conf_standalone_but_allows_conf_update(self):
        conf=deploy.hyprland_conf_target(self.env)
        target=deploy.systemd_unit_target(self.env)
        conf.path.parent.mkdir(parents=True,exist_ok=True)
        original=b"# user conf\n"
        conf.path.write_bytes(original)
        self.assertTrue(deploy.enable_standalone(self.env,self.source,self.version))
        self.assertFalse(os.path.lexists(target.activation))
        before=conf.path.read_bytes()
        self.assertEqual(before.count(deploy.HYPRLAND_BLOCK_START),1)
        with self.assertRaises(deploy.Conflict):
            self.install()
        self.assertEqual(self.file.read_bytes(),self.original)
        self.assertEqual(conf.path.read_bytes(),before)
        # Same standalone conf mode update remains allowed.
        deploy.enable_standalone(self.env,self.source,self.version,hardware=True)
        updated=conf.path.read_bytes()
        self.assertEqual(updated.count(deploy.HYPRLAND_BLOCK_START),1)
        self.assertFalse(os.path.lexists(target.activation))
        self.assertIn(f'ExecStart="{self.root}/.local/share/ananta/hyprland/releases/{self.version}/ananta-hyprland" _session --brilho\n',
                      target.path.read_text())
        deploy.disable_standalone(self.env)
        self.assertEqual(conf.path.read_bytes(),original)


class StandaloneTargetsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"home com espaço"
        self.root.mkdir(mode=0o700)
        self.env={"HOME":str(self.root)}
        theme_patch = patch.object(deploy, "_detect_theme_env", return_value={})
        theme_patch.start()
        self.addCleanup(theme_patch.stop)
        self.source=self.root/"sample"
        lab=self.source/"laboratorio"
        lab.mkdir(parents=True)
        for name in ("shell.qml","daily_session.py","daily_logind.py","daily_install.py","daily_lock.py"):
            (lab/name).write_text("stub")
        (self.source/"ananta-hyprland").write_text("#!/usr/bin/env bash\nexit 1\n")
        (self.source/"ananta-hyprland").chmod(0o700)
        self.version=deploy.version(self.source)

    def test_systemd_unit_target_enable_disable_and_killmode_process(self):
        target=deploy.systemd_unit_target(self.env)
        release=target.enable(self.source,self.version,hardware=False)
        self.assertTrue(target.path.is_file())
        text=target.path.read_text(encoding="utf-8")
        self.assertIn("After=graphical-session-pre.target",text)
        self.assertNotIn("After=graphical-session.target",text)
        self.assertIn("ConditionPathExistsGlob=%t/hypr/*/.socket.sock",text)
        self.assertIn("PartOf=graphical-session.target",text)
        self.assertIn("WantedBy=graphical-session.target",text)
        self.assertIn("KillMode=process",text)
        self.assertIn("Restart=on-failure",text)
        self.assertIn("RestartPreventExitStatus=75",text)
        self.assertIn("StartLimitIntervalSec=120",text)
        self.assertIn("StartLimitBurst=4",text)
        self.assertIn("RestartSec=2",text)
        self.assertIn(f'ExecStart="{release}/ananta-hyprland" _session\n',text)
        self.assertNotIn("--brilho",text)
        # Re-enable with hardware=True adds --brilho.
        target.enable(self.source,self.version,hardware=True)
        self.assertIn(f'ExecStart="{release}/ananta-hyprland" _session --brilho\n',target.path.read_text())
        self.assertTrue(target.disable())
        self.assertFalse(target.path.exists())
        self.assertFalse(target.disable())

    def test_systemd_unit_refuses_foreign_or_symlinked_unit(self):
        target=deploy.systemd_unit_target(self.env)
        target.unit_dir.mkdir(parents=True,mode=0o700)
        target.path.write_text("[Unit]\nDescription=Custom user unit\n",encoding="utf-8")
        with self.assertRaises(deploy.Conflict):
            target.enable(self.source,self.version)
        with self.assertRaises(deploy.Conflict):
            target.disable()
        self.assertIn("Custom user unit",target.path.read_text())
        other=target.unit_dir/"other.service"
        target.path.rename(other)
        target.path.symlink_to(other)
        with self.assertRaises(deploy.Conflict):
            target.disable()

    def test_foreign_activation_or_redirected_wants_is_preserved(self):
        target = deploy.systemd_unit_target(self.env)
        link = target.activation
        link.parent.mkdir(parents=True)
        link.symlink_to("../unrelated.service")
        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env, self.source, self.version)
        self.assertFalse(target.path.exists())
        self.assertEqual(os.readlink(link), "../unrelated.service")
        link.unlink()
        link.parent.rmdir()
        link.parent.symlink_to(self.root)
        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env, self.source, self.version)
        self.assertFalse(os.path.lexists(link))

    def test_config_rollback_and_migration_from_systemd(self):
        target = deploy.systemd_unit_target(self.env)
        conf = deploy.hyprland_conf_target(self.env)
        deploy.enable_standalone(self.env, self.source, self.version)
        original = target.path.read_bytes()
        self.assertTrue(target.activation.samefile(target.path))
        conf.path.parent.mkdir(parents=True)
        conf.path.write_bytes(b"# personal")
        with patch.object(deploy.HyprlandConfTarget, "_enable", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                deploy.enable_standalone(self.env, self.source, self.version, hardware=True)
        self.assertEqual(target.path.read_bytes(), original)
        self.assertTrue(target.activation.samefile(target.path))
        self.assertTrue(deploy.enable_standalone(self.env, self.source, self.version))
        self.assertFalse(os.path.lexists(target.activation))
        self.assertEqual(conf.path.read_bytes().count(deploy.HYPRLAND_BLOCK_START), 1)
        with patch.object(deploy.HyprlandConfTarget, "_disable", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                deploy.disable_standalone(self.env)
        self.assertEqual(target.path.read_bytes(), original)
        self.assertTrue(deploy.disable_standalone(self.env))
        self.assertFalse(deploy.disable_standalone(self.env))
        self.assertEqual(conf.path.read_bytes(), b"# personal")

    def test_duplicate_markers_leave_unit_untouched(self):
        target = deploy.systemd_unit_target(self.env)
        conf = deploy.hyprland_conf_target(self.env)
        conf.path.parent.mkdir(parents=True)
        conf.path.write_bytes(deploy.HYPRLAND_BLOCK_START + b"\n")
        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env, self.source, self.version)
        self.assertFalse(target.path.exists())
        self.assertFalse(os.path.lexists(target.activation))

    def test_hyprland_conf_marked_block_roundtrip_and_preserves_bytes(self):
        conf=self.root/".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True,mode=0o700)
        original=b"# user header\nmonitor=,preferred,auto,1\n\n# user footer\n"
        conf.write_bytes(original)
        conf.chmod(0o640)

        target=deploy.hyprland_conf_target(self.env)
        target.enable(self.source,self.version,keybinds=True,use_systemd=True)
        modified=conf.read_bytes()
        self.assertTrue(modified.startswith(original))
        self.assertIn(deploy.HYPRLAND_BLOCK_START,modified)
        self.assertIn(deploy.HYPRLAND_BLOCK_END,modified)
        self.assertIn(b"XDG_SESSION_TYPE",modified)
        self.assertIn(b"systemctl --user daemon-reload && systemctl --user start ananta-hyprland.service",modified)
        self.assertIn(b"bind = SUPER, V, global, quickshell:overviewClipboardToggle",modified)
        self.assertIn(b"bindr = SUPER, Super_L, global, quickshell:launcherToggle",modified)
        self.assertIn(b"bindr = SUPER, Super_R, global, quickshell:launcherToggle",modified)
        self.assertEqual(modified.count(b", global, quickshell:"),20)
        self.assertEqual(conf.stat().st_mode&0o777,0o640)

        # Direct exec-once mode without systemd and without keybinds.
        release=target.enable(self.source,self.version,hardware=True,keybinds=False,use_systemd=False)
        direct=conf.read_bytes()
        self.assertIn(f'exec-once = "{release}/ananta-hyprland" _session --brilho'.encode(),direct)
        self.assertNotIn(b", global, quickshell:",direct)

        # Uninstall removes only our block and restores original bytes verbatim.
        self.assertTrue(target.disable())
        self.assertEqual(conf.read_bytes(),original)
        self.assertFalse(target.disable())

    def test_standalone_enable_rejects_legacy_marker_and_allows_standalone_update(self):
        execs=self.root/".config/hypr/hyprland/execs.lua"
        execs.parent.mkdir(parents=True,mode=0o700)
        original=(b'-- do not change\nhl.on("hyprland.start", function ()\n'
                  b'    hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; exec qs -n -c end4-pC")\nend)\n')
        execs.write_bytes(original)
        deploy.enable(self.env,self.source,self.version)
        managed=execs.read_bytes()
        self.assertIn(deploy.LOCATION,managed)
        target=deploy.systemd_unit_target(self.env)
        conf=deploy.hyprland_conf_target(self.env)
        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env,self.source,self.version)
        self.assertFalse(target.path.exists())
        self.assertFalse(os.path.lexists(target.activation))
        self.assertFalse(conf.path.exists())
        self.assertEqual(execs.read_bytes(),managed)
        conf.path.parent.mkdir(parents=True,exist_ok=True)
        conf_original=b"# personal\n"
        conf.path.write_bytes(conf_original)
        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env,self.source,self.version)
        self.assertEqual(conf.path.read_bytes(),conf_original)
        self.assertFalse(target.path.exists())
        # Damaged Ananta marker is a real conflict, never silently ignored.
        deploy.disable(self.env)
        damaged=(b'hl.exec_cmd("'+deploy.LOCATION+b"0"*64+b'/broken")\n')
        execs.write_bytes(damaged)
        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env,self.source,self.version)
        self.assertFalse(target.path.exists())
        self.assertEqual(conf.path.read_bytes(),conf_original)
        # Unmarked execs.lua is ignored, so standalone can be enabled and updated.
        execs.write_bytes(original)
        self.assertTrue(deploy.enable_standalone(self.env,self.source,self.version))
        self.assertTrue(target.path.is_file())
        deploy.enable_standalone(self.env,self.source,self.version,hardware=True)
        self.assertIn(b" --brilho\n",target.path.read_bytes())
        self.assertEqual(execs.read_bytes(),original)

    def test_exec_once_imports_xdg_session_variables_without_requiring_them(self):
        target=deploy.hyprland_conf_target(self.env)
        self.assertNotIn("XDG_CONFIG_HOME",self.env)
        block=target.render_block().decode("utf-8")
        exec_lines=[line for line in block.splitlines() if line.startswith("exec-once = ")]
        self.assertEqual(len(exec_lines),1)
        command=exec_lines[0]
        import_part=command.split("&&",1)[0]
        self.assertIn("systemctl --user import-environment",import_part)
        for name in ("WAYLAND_DISPLAY","HYPRLAND_INSTANCE_SIGNATURE","XDG_CURRENT_DESKTOP",
                     "XDG_SESSION_TYPE","XDG_CONFIG_HOME","XDG_STATE_HOME","XDG_DATA_HOME",
                     "XDG_CACHE_HOME"):
            self.assertIn(name,import_part)
        # Enabling with all XDG_* undefined still works.
        target.path.parent.mkdir(parents=True)
        target.path.write_bytes(b"# user\n")
        self.assertTrue(deploy.enable_standalone(self.env,self.source,self.version))
        self.assertIn(b"XDG_CONFIG_HOME XDG_STATE_HOME XDG_DATA_HOME XDG_DATA_DIRS XDG_CACHE_HOME",
                      target.path.read_bytes())
        # And with XDG_CONFIG_HOME set, the block lives under that root.
        deploy.disable_standalone(self.env)
        custom=self.root/"xdg-config"
        custom_env={**self.env,"XDG_CONFIG_HOME":str(custom)}
        custom_conf=deploy.hyprland_conf_target(custom_env)
        custom_conf.path.parent.mkdir(parents=True)
        custom_conf.path.write_bytes(b"# custom\n")
        self.assertTrue(deploy.enable_standalone(custom_env,self.source,self.version))
        self.assertIn(b"XDG_CACHE_HOME",custom_conf.path.read_bytes())
        custom_unit=custom/"systemd/user"
        self.assertFalse(os.path.lexists(custom_unit/"graphical-session.target.wants"/deploy.SYSTEMD_UNIT_NAME))

    def test_hyprland_conf_skips_colliding_user_binds_and_roundtrips_without_trailing_newline(self):
        conf=self.root/".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True,mode=0o700)
        # No trailing newline + user binds using both literal SUPER and $mainMod / MOD4.
        original=(
            b"$mainMod = SUPER\n"
            b"bind = $mainMod, V, exec, cliphist list\n"
            b"bindl = MOD4 SHIFT, s, exec, grim\n"
            b"bind = SUPER, L, exec, swaylock"
        )
        conf.write_bytes(original)

        target=deploy.hyprland_conf_target(self.env)
        target.enable(self.source,self.version,keybinds=True,use_systemd=True)
        modified=conf.read_bytes()
        self.assertNotIn(b"quickshell:overviewClipboardToggle",modified)
        self.assertNotIn(b"quickshell:regionScreenshot",modified)
        self.assertNotIn(b"quickshell:lock",modified)
        self.assertIn(b"quickshell:settingsToggle",modified)
        self.assertIn(b"bindr = SUPER, Super_L, global, quickshell:launcherToggle",modified)
        self.assertIn(b"bindr = SUPER, Super_R, global, quickshell:launcherToggle",modified)
        self.assertEqual(modified.count(b", global, quickshell:"),17)

        # Re-enabling preserves the no-trailing-newline restoration.
        target.enable(self.source,self.version,keybinds=True,use_systemd=True)
        self.assertTrue(target.disable())
        self.assertEqual(conf.read_bytes(),original)

    def test_hyprland_conf_skips_bound_launcher_alias_and_binds_free_one(self):
        conf=self.root/".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True,mode=0o700)
        target=deploy.hyprland_conf_target(self.env)
        for line in (
            b"bindr = SUPER, Super_L, global, quickshell:something\n",
            b"bindr = , Super_L, global, quickshell:something\n",
        ):
            with self.subTest(line=line):
                original=b"# personal\n"+line
                conf.write_bytes(original)
                target.enable(self.source,self.version,keybinds=True,use_systemd=True)
                modified=conf.read_bytes()
                block=modified[slice(*deploy.locate_hyprland_block(modified))]
                self.assertNotIn(
                    b"bindr = SUPER, Super_L, global, quickshell:launcherToggle", block
                )
                self.assertIn(
                    b"bindr = SUPER, Super_R, global, quickshell:launcherToggle", block
                )
                self.assertEqual(block.count(b", global, quickshell:"),19)
                self.assertTrue(target.disable())
                self.assertEqual(conf.read_bytes(),original)

    def test_escape_systemd_exec_rejects_expansion_hazards(self):
        for bad in ("/tmp/a%b", "/tmp/a$b", "/tmp/a\\b", '/tmp/a"b', "/tmp/a\nb"):
            with self.subTest(bad=bad), self.assertRaises(deploy.Conflict):
                deploy._escape_systemd_exec(Path(bad))

    def test_hyprland_conf_refuses_malformed_markers_and_symlinks(self):
        conf=self.root/".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True,mode=0o700)
        target=deploy.hyprland_conf_target(self.env)
        bad_docs=(
            b"# >>> ananta-hyprland >>>\nno end\n",
            b"# <<< ananta-hyprland <<<\nno start\n",
            b"# <<< ananta-hyprland <<<\n# >>> ananta-hyprland >>>\n",
            b"# >>> ananta-hyprland >>>\n# >>> ananta-hyprland >>>\n# <<< ananta-hyprland <<<\n",
        )
        for doc in bad_docs:
            with self.subTest(doc=doc):
                conf.write_bytes(doc)
                with self.assertRaises(deploy.Conflict):
                    target.enable(self.source,self.version)
                with self.assertRaises(deploy.Conflict):
                    target.disable()
                self.assertEqual(conf.read_bytes(),doc)
        other=conf.with_name("real.conf")
        conf.write_bytes(b"monitor=,preferred,auto,1\n")
        conf.rename(other)
        conf.symlink_to(other)
        with self.assertRaises(deploy.Conflict):
            target.enable(self.source,self.version)

    def test_hyprland_lua_target_roundtrip_preserves_bytes_mode_and_backup(self):
        lua=self.root/".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True,mode=0o700)
        original=b"-- personal\nhl.config({ general = { gaps_in = 5 } })\n"
        lua.write_bytes(original)
        lua.chmod(0o640)

        target=deploy.hyprland_lua_target(self.env)
        release=target.enable(self.source,self.version)
        self.assertEqual(release.name,self.version)
        modified=lua.read_bytes()
        self.assertTrue(modified.startswith(original))
        self.assertIn(deploy.HYPRLAND_LUA_BLOCK_START,modified)
        self.assertIn(deploy.HYPRLAND_LUA_BLOCK_END,modified)
        self.assertIn(b"systemctl --user start ananta-hyprland.service",modified)
        self.assertEqual(modified.count(deploy.HYPRLAND_LUA_BLOCK_START),1)
        self.assertEqual(lua.stat().st_mode&0o777,0o640)
        backup=self.root/".local/share/ananta/hyprland"/(
            "hyprland-"+hashlib.sha256(original).hexdigest()+".lua"
        )
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_bytes(),original)
        self.assertEqual(backup.stat().st_mode&0o777,0o600)

        # Re-enabling is idempotent and keeps the immutable backup untouched.
        target.enable(self.source,self.version)
        self.assertEqual(lua.read_bytes(),modified)
        self.assertEqual(lua.stat().st_mode&0o777,0o640)
        self.assertEqual(backup.read_bytes(),original)
        backup.write_bytes(b"tampered")
        with self.assertRaises(deploy.Conflict):
            target.enable(self.source,self.version)
        self.assertEqual(lua.read_bytes(),modified)
        backup.write_bytes(original)

        self.assertTrue(target.disable())
        self.assertEqual(lua.read_bytes(),original)
        self.assertEqual(lua.stat().st_mode&0o777,0o640)
        self.assertFalse(target.disable())

    def test_hyprland_lua_direct_mode_hardware_without_keybinds_and_trim_marker(self):
        lua=self.root/".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True,mode=0o700)
        original=b"-- no trailing newline\nhl.config({ general = { gaps_in = 5 } })"
        lua.write_bytes(original)
        lua.chmod(0o640)

        target=deploy.hyprland_lua_target(self.env)
        release=target.enable(
            self.source,self.version,hardware=True,keybinds=False,use_systemd=False
        )
        modified=lua.read_bytes()
        self.assertIn(deploy.HYPRLAND_LUA_NO_TRAIL_MARKER,modified)
        self.assertIn(
            f'hl.exec_cmd("\\"{release}/ananta-hyprland\\" _session --brilho")'.encode(),
            modified,
        )
        self.assertNotIn(b"systemctl --user",modified)
        self.assertNotIn(b"hl.bind",modified)
        self.assertNotIn(b"__ananta_keybinds_v1",modified)
        self.assertIn(original+b"\n"+deploy.HYPRLAND_LUA_BLOCK_START,modified)
        self.assertEqual(lua.stat().st_mode&0o777,0o640)

        target.enable(
            self.source,self.version,hardware=True,keybinds=False,use_systemd=False
        )
        self.assertEqual(lua.read_bytes(),modified)
        self.assertTrue(target.disable())
        self.assertEqual(lua.read_bytes(),original)

        # A final newline is preserved without the trim marker.
        with_trailing=original+b"\n"
        lua.write_bytes(with_trailing)
        target.enable(self.source,self.version,keybinds=False)
        self.assertNotIn(deploy.HYPRLAND_LUA_NO_TRAIL_MARKER,lua.read_bytes())
        self.assertTrue(target.disable())
        self.assertEqual(lua.read_bytes(),with_trailing)

    def test_hyprland_lua_managed_keybinds_and_global_shortcuts(self):
        lua=self.root/".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True,mode=0o700)
        lua.write_bytes(b"-- personal\n")
        target=deploy.hyprland_lua_target(self.env)
        target.enable(self.source,self.version)
        text=lua.read_text(encoding="utf-8")
        self.assertIn("__ananta_keybinds_v1 = __ananta_keybinds_v1 or {}",text)
        self.assertIn(
            '__ananta_bind("shell_launcher", "Super_L", '
            'hl.dsp.global("ananta:shell_launcher_tap"), { release = true })',
            text,
        )
        for name,chord in (
            ("shell_settings","SUPER + I"),
            ("shell_wallpaper","SUPER + W"),
            ("shell_bar","SUPER + B"),
            ("shell_keys","SUPER + slash"),
        ):
            self.assertIn(
                f'__ananta_bind("{name}", "{chord}", hl.dsp.global("ananta:{name}"))',
                text,
            )
        self.assertEqual(text.count('hl.bind("'),14)
        for name in (
            "settingsToggle","wallpaperSelectorToggle","barToggle","cheatsheetToggle"
        ):
            self.assertNotIn(f"quickshell:{name}",text)
        for chord in ("SUPER + I","SUPER + W","SUPER + B","SUPER + slash"):
            self.assertEqual(text.count(f'"{chord}"'),1,chord)
        for name in (
            "overviewClipboardToggle","overviewWorkspacesToggle","overviewEmojiToggle",
            "sidebarLeftToggle","sidebarRightToggle","sessionToggle",
            "mediaControlsToggle","regionScreenshot","regionRecord",
            "wallpaperSelectorRandom","toggleLightDark","panelFamilyCycle",
            "lock","overlayToggle"
        ):
            self.assertIn(f'hl.dsp.global("quickshell:{name}")',text)
        # Both physical Super keys share the shell_launcher handle and
        # description, and only the free alias is emitted beside a personal bind.
        expected = {
            key: f'__ananta_bind("shell_launcher", "{key}", '
                 'hl.dsp.global("ananta:shell_launcher_tap"), { release = true })'
            for key in ("Super_L", "Super_R")
        }
        for key, line in expected.items():
            self.assertEqual(text.count(line), 1, key)
            self.assertEqual(text.count(f'"{key}"'), 1, key)
        self.assertNotIn('hl.dsp.global("ananta:shell_launcher")', text)
        self.assertEqual(text.count('description = "Ananta · "'), 1)
        target.enable(self.source, self.version)
        self.assertEqual(lua.read_text(encoding="utf-8").count(expected["Super_L"]), 1)
        self.assertEqual(lua.read_text(encoding="utf-8").count(expected["Super_R"]), 1)
        for personal_key, blocked, free in (
            ("Super_L", "Super_L", "Super_R"), ("Super_R", "Super_R", "Super_L")
        ):
            with self.subTest(personal_key=personal_key):
                personal = (
                    f'hl.bind("{personal_key}", hl.dsp.exec_cmd("personal-{personal_key}"), '
                    "{ release = true })\n"
                ).encode()
                lua.write_bytes(b"-- personal\n" + personal)
                target.enable(self.source, self.version)
                modified = lua.read_bytes()
                self.assertEqual(modified.count(personal), 1)
                current = modified.decode()
                self.assertNotIn(expected[blocked], current)
                self.assertEqual(current.count(expected[free]), 1)
        both = (
            b'hl.bind("Super_L", hl.dsp.exec_cmd("personal-left"))\n'
            b'hl.bind("Super_R", hl.dsp.exec_cmd("personal-right"))\n'
        )
        lua.write_bytes(both)
        target.enable(self.source, self.version)
        modified = lua.read_bytes()
        self.assertEqual(modified.count(both), 1)
        current = modified.decode()
        self.assertNotIn(expected["Super_L"], current)
        self.assertNotIn(expected["Super_R"], current)

    def test_hyprland_conf_launcher_aliases_preserve_personal_super_binds(self):
        conf = self.root / ".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True, mode=0o700)
        target = deploy.hyprland_conf_target(self.env)
        expected = {
            key: f"bindr = SUPER, {key}, global, quickshell:launcherToggle".encode()
            for key in ("Super_L", "Super_R")
        }
        conf.write_bytes(b"# personal\n")
        target.enable(self.source, self.version)
        block = conf.read_bytes()[slice(*deploy.locate_hyprland_block(conf.read_bytes()))]
        for key, line in expected.items():
            self.assertEqual(block.count(line), 1, key)
        for personal_key, blocked, free in (
            ("Super_L", "Super_L", "Super_R"), ("Super_R", "Super_R", "Super_L")
        ):
            with self.subTest(personal_key=personal_key):
                personal = f"bindr = SUPER, {personal_key}, global, quickshell:personal\n".encode()
                conf.write_bytes(b"# personal\n" + personal)
                target.enable(self.source, self.version)
                modified = conf.read_bytes()
                self.assertEqual(modified.count(personal), 1)
                block = modified[slice(*deploy.locate_hyprland_block(modified))]
                self.assertNotIn(expected[blocked], block)
                self.assertEqual(block.count(expected[free]), 1)
        both = (
            b"bindr = SUPER, Super_L, global, quickshell:left\n"
            b"bindr = SUPER, Super_R, global, quickshell:right\n"
        )
        conf.write_bytes(both)
        target.enable(self.source, self.version)
        modified = conf.read_bytes()
        self.assertEqual(modified.count(both), 1)
        block = modified[slice(*deploy.locate_hyprland_block(modified))]
        self.assertNotIn(expected["Super_L"], block)
        self.assertNotIn(expected["Super_R"], block)

    def test_repair_keeps_legacy_workspace_keys_and_respects_user_binds(self):
        lua=self.root/'.config/hypr/hyprland.lua'
        lua.parent.mkdir(parents=True,mode=0o700)
        user=b'hl.bind("SUPER + 3", hl.dsp.focus({workspace=8}))\n'
        target=deploy.hyprland_lua_target(self.env)
        for original in (user + deploy.HYPRLAND_LUA_BLOCK_START + b'\n' +
                         b'anantaManaged("shell_space_" .. i, "SUPER + " .. key, hl.dsp.focus({ workspace = i }))\n' +
                         deploy.HYPRLAND_LUA_BLOCK_END+b'\n',
                         user+'-- Fechar janela, foco com setas e espaços são gerenciados pelo bloco da Ananta no fim do arquivo.\n'.encode()):
            lua.write_bytes(original)
            for _ in range(2):
                target.enable(self.source,self.version)
                text=lua.read_text()
                self.assertEqual(text.count('"SUPER + 3"'),1)
                for i in range(1,11):
                    if i!=3:
                        self.assertIn(f'__ananta_bind("shell_space_{i}", "SUPER + {i%10}", hl.dsp.focus({{ workspace = {i} }}))',text)
                    self.assertIn(f'__ananta_bind("shell_send_{i}", "SUPER + SHIFT + {i%10}", hl.dsp.window.move({{ workspace = {i} }}))',text)
                for name in ('shell_terminal','shell_files','focus_left','focus_right','focus_up','focus_down','close'):
                    self.assertEqual(text.count(f'__ananta_bind("{name}"'),1)

    def test_extract_existing_lua_binds_skips_user_binds_and_ignores_comments(self):
        source=(
            b'local mainMod = "SUPER"\n'
            b'hl.bind(mainMod .. " + V", hl.dsp.global("quickshell:overviewClipboardToggle"))\n'
            b'hl.bind("MOD4 + SHIFT + s", hl.dsp.global("quickshell:regionScreenshot"))\n'
            b'hl.bind("Super_L", hl.dsp.global("ananta:shell_launcher"), { release = true })\n'
            b'hl.bind(\n    mainMod .. " + L",\n    hl.dsp.global("quickshell:lock")\n)\n'
            b'-- hl.bind(mainMod .. " + M", hl.dsp.global("quickshell:mediaControlsToggle"))\n'
            b'--[[ hl.bind("SUPER + A", hl.dsp.global("quickshell:sidebarLeftToggle")) ]]\n'
        )
        binds=deploy._extract_existing_lua_binds(source)
        self.assertEqual(
            binds,
            {
                (("SUPER",),"v"),
                (("SHIFT","SUPER"),"s"),
                ((),"super_l"),
                (("SUPER",),"l"),
            },
        )
        block=deploy.hyprland_lua_target(self.env).render_block(existing_binds=binds)
        text=block.decode("utf-8")
        self.assertNotIn('__ananta_bind("shell_launcher", "Super_L"',text)
        self.assertIn('__ananta_bind("shell_launcher", "Super_R"',text)
        for name in ("overviewClipboardToggle","regionScreenshot","lock"):
            self.assertNotIn(f"quickshell:{name}",text)
        self.assertIn("quickshell:mediaControlsToggle",text)
        self.assertIn("quickshell:sidebarLeftToggle",text)

    def test_enable_standalone_prefers_unmarked_hyprland_lua_over_conf(self):
        conf=self.root/".config/hypr/hyprland.conf"
        lua=self.root/".config/hypr/hyprland.lua"
        conf.parent.mkdir(parents=True,mode=0o700)
        conf_original=b"# conf\nmonitor=,preferred,auto,1\n"
        lua_original=b"-- lua\nhl.config({ general = { gaps_in = 5 } })\n"
        conf.write_bytes(conf_original)
        lua.write_bytes(lua_original)

        self.assertEqual(
            deploy.enable_standalone(self.env,self.source,self.version),"hyprland.lua"
        )
        self.assertIn(deploy.HYPRLAND_LUA_BLOCK_START,lua.read_bytes())
        self.assertEqual(conf.read_bytes(),conf_original)
        unit=deploy.systemd_unit_target(self.env)
        self.assertTrue(unit.path.is_file())
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertTrue(deploy.disable_standalone(self.env))
        self.assertEqual(lua.read_bytes(),lua_original)
        self.assertEqual(conf.read_bytes(),conf_original)
        self.assertFalse(unit.path.exists())

    def test_enable_standalone_updates_managed_conf_when_lua_is_added(self):
        conf=self.root/".config/hypr/hyprland.conf"
        lua=self.root/".config/hypr/hyprland.lua"
        conf.parent.mkdir(parents=True,mode=0o700)
        conf_original=b"# conf\n"
        conf.write_bytes(conf_original)
        self.assertEqual(
            deploy.enable_standalone(self.env,self.source,self.version),"hyprland.conf"
        )
        conf_managed=conf.read_bytes()
        self.assertEqual(conf_managed.count(deploy.HYPRLAND_BLOCK_START),1)
        lua_original=b"-- added later\nhl.config({ general = { gaps_in = 4 } })\n"
        lua.write_bytes(lua_original)
        unit=deploy.systemd_unit_target(self.env)
        self.assertFalse(os.path.lexists(unit.activation))

        self.assertEqual(
            deploy.enable_standalone(self.env,self.source,self.version,hardware=True),
            "hyprland.conf",
        )
        self.assertEqual(lua.read_bytes(),lua_original)
        after=conf.read_bytes()
        self.assertEqual(after.count(deploy.HYPRLAND_BLOCK_START),1)
        self.assertEqual(after,conf_managed)
        self.assertIn(b" --brilho\n",unit.path.read_bytes())
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertTrue(deploy.disable_standalone(self.env))
        self.assertEqual(conf.read_bytes(),conf_original)
        self.assertEqual(lua.read_bytes(),lua_original)

    def test_enable_standalone_and_login_pin_reject_both_managed_blocks(self):
        conf=self.root/".config/hypr/hyprland.conf"
        lua=self.root/".config/hypr/hyprland.lua"
        conf.parent.mkdir(parents=True,mode=0o700)
        conf.write_bytes(b"# conf\n")
        lua_original=b"-- lua\nhl.config({ general = { gaps_in = 5 } })\n"
        lua.write_bytes(lua_original)
        self.assertEqual(
            deploy.enable_standalone(self.env,self.source,self.version),"hyprland.lua"
        )
        deploy.hyprland_conf_target(self.env).enable(self.source,self.version)
        unit=deploy.systemd_unit_target(self.env)
        unit_before=unit.path.read_bytes()
        lua_before=lua.read_bytes()
        conf_before=conf.read_bytes()
        self.assertIn(deploy.HYPRLAND_LUA_BLOCK_START,lua_before)
        self.assertIn(deploy.HYPRLAND_BLOCK_START,conf_before)

        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env,self.source,self.version,hardware=True)
        self.assertEqual(unit.path.read_bytes(),unit_before)
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertEqual(lua.read_bytes(),lua_before)
        self.assertEqual(conf.read_bytes(),conf_before)

        with self.assertRaises(deploy.Conflict):
            deploy.login_pin(self.env)
        with self.assertRaises(deploy.Conflict):
            deploy.login_pin(self.env,replace=(self.version,"a"*64))
        self.assertEqual(unit.path.read_bytes(),unit_before)
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertEqual(lua.read_bytes(),lua_before)
        self.assertEqual(conf.read_bytes(),conf_before)

    def test_hyprland_lua_rollback_on_io_failure_preserves_unit_state(self):
        lua=self.root/".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True,mode=0o700)
        original=b"-- lua\nhl.config({ general = { gaps_in = 5 } })\n"
        lua.write_bytes(original)
        self.assertEqual(
            deploy.enable_standalone(self.env,self.source,self.version),"hyprland.lua"
        )
        unit=deploy.systemd_unit_target(self.env)
        unit_before=unit.path.read_bytes()
        lua_before=lua.read_bytes()
        self.assertFalse(os.path.lexists(unit.activation))
        with patch.object(deploy.HyprlandLuaTarget,"_enable",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                deploy.enable_standalone(self.env,self.source,self.version,hardware=True)
        self.assertEqual(unit.path.read_bytes(),unit_before)
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertEqual(lua.read_bytes(),lua_before)
        with patch.object(deploy.HyprlandLuaTarget,"_disable",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                deploy.disable_standalone(self.env)
        self.assertEqual(unit.path.read_bytes(),unit_before)
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertEqual(lua.read_bytes(),lua_before)
        self.assertTrue(deploy.disable_standalone(self.env))
        self.assertFalse(unit.path.exists())
        self.assertFalse(os.path.lexists(unit.activation))
        self.assertEqual(lua.read_bytes(),original)
        self.assertFalse(deploy.disable_standalone(self.env))

    def test_hyprland_lua_refuses_malformed_markers_and_symlinks(self):
        lua=self.root/".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True,mode=0o700)
        target=deploy.hyprland_lua_target(self.env)
        unit=deploy.systemd_unit_target(self.env)
        bad_docs=(
            deploy.HYPRLAND_LUA_BLOCK_START+b"\nno end\n",
            deploy.HYPRLAND_LUA_BLOCK_END+b"\nno start\n",
            deploy.HYPRLAND_LUA_BLOCK_END+b"\n"+deploy.HYPRLAND_LUA_BLOCK_START+b"\n",
            deploy.HYPRLAND_LUA_BLOCK_START+b"\n"+deploy.HYPRLAND_LUA_BLOCK_START
            +b"\n"+deploy.HYPRLAND_LUA_BLOCK_END+b"\n",
        )
        for doc in bad_docs:
            with self.subTest(doc=doc):
                lua.write_bytes(doc)
                with self.assertRaises(deploy.Conflict):
                    target.enable(self.source,self.version)
                with self.assertRaises(deploy.Conflict):
                    target.disable()
                with self.assertRaises(deploy.Conflict):
                    deploy.enable_standalone(self.env,self.source,self.version)
                self.assertEqual(lua.read_bytes(),doc)
                self.assertFalse(unit.path.exists())
                self.assertFalse(os.path.lexists(unit.activation))
        real=lua.with_name("real.lua")
        real.write_bytes(b"-- real\n")
        lua.write_bytes(b"-- placeholder\n")
        lua.unlink()
        lua.symlink_to(real)
        with self.assertRaises(deploy.Conflict):
            target.enable(self.source,self.version)
        with self.assertRaises(deploy.Conflict):
            target.disable()
        with self.assertRaises(deploy.Conflict):
            deploy.enable_standalone(self.env,self.source,self.version)
        self.assertEqual(real.read_bytes(),b"-- real\n")
        self.assertFalse(unit.path.exists())
        self.assertFalse(os.path.lexists(unit.activation))

    def test_legacy_enable_rejects_active_lua_standalone_block(self):
        execs=self.root/".config/hypr/hyprland/execs.lua"
        execs.parent.mkdir(parents=True,mode=0o700)
        original_execs=(
            b'-- do not change\nhl.on("hyprland.start", function ()\n'
            b'    hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; exec qs -n -c end4-pC")\nend)\n'
        )
        execs.write_bytes(original_execs)
        lua=self.root/".config/hypr/hyprland.lua"
        original_lua=b"-- lua\nhl.config({ general = { gaps_in = 5 } })\n"
        lua.write_bytes(original_lua)
        self.assertEqual(
            deploy.enable_standalone(self.env,self.source,self.version),"hyprland.lua"
        )
        unit=deploy.systemd_unit_target(self.env)
        unit_before=unit.path.read_bytes()
        lua_before=lua.read_bytes()
        self.assertTrue(deploy._standalone_present(self.env))
        with self.assertRaises(deploy.Conflict):
            deploy.enable(self.env,self.source,self.version)
        self.assertEqual(execs.read_bytes(),original_execs)
        self.assertEqual(lua.read_bytes(),lua_before)
        self.assertEqual(unit.path.read_bytes(),unit_before)
        self.assertTrue(deploy.disable_standalone(self.env))
        self.assertFalse(deploy._standalone_present(self.env))
        self.assertEqual(lua.read_bytes(),original_lua)
        release=deploy.enable(self.env,self.source,self.version)
        self.assertEqual(release.name,self.version)
        self.assertIn(deploy.LOCATION,execs.read_bytes())

    @unittest.skipUnless(shutil.which("Hyprland"),"Hyprland unavailable")
    def test_hyprland_lua_passes_real_compositor_config_verification(self):
        lua=self.root/".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True,mode=0o700)
        lua.write_bytes(b"-- minimal config\nhl.config({ general = { gaps_in = 5 } })\n")
        target=deploy.hyprland_lua_target(self.env)
        target.enable(self.source,self.version)
        runtime=self.root/"runtime"
        runtime.mkdir(mode=0o700)
        hyprland=shutil.which("Hyprland")
        result=subprocess.run(
            [hyprland,"--verify-config","--config",str(lua)],
            capture_output=True,text=True,timeout=30,
            env={
                "HOME":str(self.root),
                "XDG_RUNTIME_DIR":str(runtime),
                "PATH":os.environ.get("PATH","/usr/bin:/bin"),
            },
        )
        combined=result.stdout+result.stderr
        self.assertEqual(result.returncode,0,combined)
        self.assertIn("config ok",combined)


    def test_normalize_keyboard_preset(self):
        self.assertIsNone(deploy.normalize_keyboard_preset(None))
        self.assertIsNone(deploy.normalize_keyboard_preset(""))
        self.assertEqual(deploy.normalize_keyboard_preset("br"), ("br", "pc105", "abnt2"))
        self.assertEqual(
            deploy.normalize_keyboard_preset(" BR-ABNT2 "), ("br", "pc105", "abnt2")
        )
        self.assertEqual(deploy.normalize_keyboard_preset("abnt2"), ("br", "pc105", "abnt2"))
        self.assertEqual(deploy.normalize_keyboard_preset("us"), ("us", "", ""))
        self.assertEqual(deploy.normalize_keyboard_preset("us-intl"), ("us", "", "intl"))
        self.assertEqual(deploy.normalize_keyboard_preset("latam"), ("latam", "", ""))
        for bad in ("unknown", "  ", 123, "br intl"):
            with self.subTest(bad=bad), self.assertRaises(deploy.Conflict):
                deploy.normalize_keyboard_preset(bad)

    def test_keyboard_preset_renders_conf_and_lua_without_changing_defaults(self):
        conf = deploy.hyprland_conf_target(self.env)
        lua = deploy.hyprland_lua_target(self.env)
        self.assertEqual(conf.render_block(), conf.render_block(keyboard=None))
        self.assertEqual(lua.render_block(), lua.render_block(keyboard=None))
        conf_text = conf.render_block(keyboard="br-abnt2").decode("utf-8")
        self.assertIn(
            "input {\n    kb_layout = br\n    kb_model = pc105\n    kb_variant = abnt2\n}\n",
            conf_text,
        )
        lua_text = lua.render_block(keyboard="br-abnt2").decode("utf-8")
        self.assertIn(
            'hl.config({ input = { kb_layout = "br", kb_model = "pc105", kb_variant = "abnt2" } })',
            lua_text,
        )
        us_conf = conf.render_block(keyboard="us").decode("utf-8")
        self.assertIn("input {\n    kb_layout = us\n}\n", us_conf)
        self.assertNotIn("kb_model", us_conf)
        self.assertIn(
            'hl.config({ input = { kb_layout = "us" } })',
            lua.render_block(keyboard="us").decode("utf-8"),
        )
        for target in (conf, lua):
            with self.assertRaises(deploy.Conflict):
                target.render_block(keyboard="no-such")

    def test_enable_targets_with_keyboard_and_restores_original(self):
        conf_file = self.root / ".config/hypr/hyprland.conf"
        conf_file.parent.mkdir(parents=True, mode=0o700)
        original_conf = b"# mine\n"
        conf_file.write_bytes(original_conf)
        conf = deploy.hyprland_conf_target(self.env)
        conf.enable(self.source, self.version, keyboard="br-abnt2")
        self.assertIn(
            b"    kb_layout = br\n    kb_model = pc105\n    kb_variant = abnt2\n",
            conf_file.read_bytes(),
        )
        with self.assertRaises(deploy.Conflict):
            conf.enable(self.source, self.version, keyboard="nope")
        self.assertTrue(conf.disable())
        self.assertEqual(conf_file.read_bytes(), original_conf)

        lua_file = self.root / ".config/hypr/hyprland.lua"
        original_lua = b"-- mine\n"
        lua_file.write_bytes(original_lua)
        lua = deploy.hyprland_lua_target(self.env)
        lua.enable(self.source, self.version, keyboard="us-intl")
        self.assertIn(
            b'hl.config({ input = { kb_layout = "us", kb_variant = "intl" } })',
            lua_file.read_bytes(),
        )
        with self.assertRaises(deploy.Conflict):
            lua.enable(self.source, self.version, keyboard="nope")
        self.assertTrue(lua.disable())
        self.assertEqual(lua_file.read_bytes(), original_lua)

    def test_inspect_compositor_target_modes_and_shortcuts(self):
        fresh = self.root / "fresh-inspect"
        fresh.mkdir(mode=0o700)
        result = deploy.inspect_compositor_target({"HOME": str(fresh)}, template_dirs=())
        self.assertEqual(
            result,
            {
                "compositor": "hyprland",
                "mode": "systemd",
                "path": "",
                "has_block": False,
                "backup_supported": False,
                "preserved_shortcuts": 0,
                "managed_shortcuts": 20,
            },
        )
        self.assertFalse((fresh / ".config").exists())

        execs = fresh / ".config/hypr/hyprland/execs.lua"
        execs.parent.mkdir(parents=True, mode=0o700)
        execs.write_bytes(
            b'hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; exec qs -n -c end4-pC")\n'
        )
        result = deploy.inspect_compositor_target({"HOME": str(fresh)}, template_dirs=())
        self.assertEqual(result["mode"], "end4")
        self.assertEqual(result["path"], str(execs))
        self.assertFalse(result["has_block"])

        lua_home = self.root / "lua-inspect"
        lua_home.mkdir(mode=0o700)
        lua_env = {"HOME": str(lua_home)}
        lua = lua_home / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True, mode=0o700)
        lua.write_bytes(
            b'-- user\n'
            b'hl.bind("SUPER + V", hl.dsp.global("x"))\n'
            b'hl.bind("Super_L", hl.dsp.global("y"), { release = true })\n'
        )
        result = deploy.inspect_compositor_target(lua_env, template_dirs=())
        self.assertEqual(result["mode"], "hyprland.lua")
        self.assertEqual(result["path"], str(lua))
        self.assertFalse(result["has_block"])
        self.assertTrue(result["backup_supported"])
        self.assertEqual(result["preserved_shortcuts"], 2)
        self.assertEqual(result["managed_shortcuts"], 18)
        deploy.hyprland_lua_target(lua_env).enable(self.source, self.version)
        result = deploy.inspect_compositor_target(lua_env, template_dirs=())
        self.assertTrue(result["has_block"])
        self.assertEqual(result["preserved_shortcuts"], 2)
        self.assertEqual(result["managed_shortcuts"], 18)

        conf_home = self.root / "conf-inspect"
        conf_home.mkdir(mode=0o700)
        conf_env = {"HOME": str(conf_home)}
        conf = conf_home / ".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True, mode=0o700)
        conf.write_bytes(
            b"$mainMod = SUPER\n"
            b"bind = $mainMod, V, exec, cliphist\n"
            b"bindr = SUPER, Super_L, global, mine\n"
        )
        result = deploy.inspect_compositor_target(conf_env, template_dirs=())
        self.assertEqual(result["mode"], "hyprland.conf")
        self.assertEqual(result["path"], str(conf))
        self.assertFalse(result["has_block"])
        self.assertTrue(result["backup_supported"])
        self.assertEqual(result["preserved_shortcuts"], 2)
        self.assertEqual(result["managed_shortcuts"], 18)
        deploy.hyprland_conf_target(conf_env).enable(self.source, self.version)
        result = deploy.inspect_compositor_target(conf_env, template_dirs=())
        self.assertTrue(result["has_block"])
        self.assertEqual(result["preserved_shortcuts"], 2)
        self.assertEqual(result["managed_shortcuts"], 18)

        seed_lua_home = self.root / "seed-lua-home"
        seed_lua_home.mkdir(mode=0o700)
        templates = self.root / "tpl-lua"
        templates.mkdir(mode=0o700)
        (templates / "hyprland.lua").write_text("-- stock\n", encoding="utf-8")
        result = deploy.inspect_compositor_target(
            {"HOME": str(seed_lua_home)}, template_dirs=(templates,), trusted_uid=os.getuid()
        )
        self.assertEqual(result["mode"], "seed:hyprland.lua")
        self.assertEqual(result["path"], str(seed_lua_home / ".config/hypr/hyprland.lua"))
        self.assertFalse(result["has_block"])
        self.assertEqual(result["preserved_shortcuts"], 0)
        self.assertEqual(result["managed_shortcuts"], 20)
        self.assertFalse((seed_lua_home / ".config").exists())

        seed_conf_home = self.root / "seed-conf-home"
        seed_conf_home.mkdir(mode=0o700)
        templates_conf = self.root / "tpl-conf"
        templates_conf.mkdir(mode=0o700)
        (templates_conf / "hyprland.conf").write_text(
            "autogenerated = 1\nbind = SUPER, V, exec, cliphist\n", encoding="utf-8"
        )
        result = deploy.inspect_compositor_target(
            {"HOME": str(seed_conf_home)}, template_dirs=(templates_conf,),
            trusted_uid=os.getuid(),
        )
        self.assertEqual(result["mode"], "seed:hyprland.conf")
        self.assertEqual(result["path"], str(seed_conf_home / ".config/hypr/hyprland.conf"))
        self.assertEqual(result["preserved_shortcuts"], 1)
        self.assertEqual(result["managed_shortcuts"], 19)
        self.assertFalse((seed_conf_home / ".config").exists())

    def test_shortcut_counts_track_super_aliases_individually(self):
        conf = b"bindr = , Super_R, global, quickshell:personal\n"
        lua = b'hl.bind("Super_R", hl.dsp.global("personal"), { release = true })\n'
        self.assertEqual(deploy._conf_shortcut_counts(conf), (1, 19))
        self.assertEqual(deploy._lua_shortcut_counts(lua), (1, 19))

    def test_inspect_compositor_target_falls_back_on_unsafe_or_malformed(self):
        bad_home = self.root / "bad-inspect"
        bad_home.mkdir(mode=0o700)
        lua = bad_home / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True, mode=0o700)
        malformed = deploy.HYPRLAND_LUA_BLOCK_START + b"\nno end\n"
        lua.write_bytes(malformed)
        result = deploy.inspect_compositor_target({"HOME": str(bad_home)}, template_dirs=())
        self.assertEqual(result["mode"], "systemd")
        self.assertEqual(result["path"], "")
        self.assertFalse(result["has_block"])
        self.assertFalse(result["backup_supported"])
        self.assertEqual(result["preserved_shortcuts"], 0)
        self.assertEqual(result["managed_shortcuts"], 20)
        self.assertEqual(lua.read_bytes(), malformed)
        self.assertEqual(
            deploy.inspect_compositor_target({}, template_dirs=())["mode"], "systemd"
        )

        fresh = self.root / "untrusted-seed"
        fresh.mkdir(mode=0o700)
        templates = self.root / "tpl-untrusted"
        templates.mkdir(mode=0o700)
        (templates / "hyprland.lua").write_text("-- x\n", encoding="utf-8")
        result = deploy.inspect_compositor_target(
            {"HOME": str(fresh)}, template_dirs=(templates,), trusted_uid=os.getuid() + 1
        )
        self.assertEqual(result["mode"], "systemd")
        self.assertFalse((fresh / ".config").exists())

    def _write_unit(self, pin: str, *, hardware: bool = False):
        unit = deploy.systemd_unit_target(self.env)
        unit.unit_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        releases = self.root / ".local/share/ananta/hyprland/releases"
        unit.path.write_bytes(unit.render(releases / pin, hardware=hardware))
        unit.path.chmod(0o644)
        return unit

    def _old_conf_block(self) -> bytes:
        block = deploy.hyprland_conf_target(self.env).render_block()
        return b"".join(
            line for line in block.splitlines(keepends=True)
            if b"quickshell:launcherToggle" not in line
        )

    def _legacy_execs(self) -> bytes:
        execs = self.root / ".config/hypr/hyprland/execs.lua"
        execs.parent.mkdir(parents=True, mode=0o700)
        original = (
            b'-- do not change\nhl.on("hyprland.start", function ()\n'
            b'    hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; exec qs -n -c end4-pC")\nend)\n'
        )
        execs.write_bytes(original)
        return execs

    def test_theme_env_emission_in_conf_and_lua_before_autostart(self):
        conf = deploy.hyprland_conf_target(self.env)
        lua = deploy.hyprland_lua_target(self.env)
        conf_text = conf.render_block(theme_env=THEME_ENV).decode("utf-8")
        lua_text = lua.render_block(theme_env=THEME_ENV).decode("utf-8")
        for key, value in THEME_ENV.items():
            line = f"env = {key},{value}\n"
            self.assertIn(line, conf_text)
            self.assertLess(conf_text.index(line), conf_text.index("exec-once = "))
            self.assertIn(f'hl.env("{key}", "{value}")\n', lua_text)
            self.assertLess(lua_text.index(f'hl.env("{key}", "{value}")'),
                            lua_text.index('hl.on("hyprland.start"'))

    def test_theme_env_skips_user_defined_vars_outside_block(self):
        conf_path = self.root / ".config/hypr/hyprland.conf"
        conf_path.parent.mkdir(parents=True, mode=0o700)
        original_conf = (
            b"# user config\n"
            b"env = QT_QPA_PLATFORMTHEME,gtk\n"
        )
        conf_path.write_bytes(original_conf)
        conf = deploy.hyprland_conf_target(self.env)
        with patch.object(deploy, "_detect_theme_env", return_value=THEME_ENV):
            conf.enable(self.source, self.version)
        text = conf_path.read_text(encoding="utf-8")
        self.assertNotIn("env = QT_QPA_PLATFORMTHEME,", text.split("# >>> ananta-hyprland >>>")[1])
        self.assertIn("env = KDE_SESSION_VERSION,6\n", text)
        self.assertTrue(conf.disable())
        self.assertEqual(conf_path.read_bytes(), original_conf)

        lua_path = self.root / ".config/hypr/hyprland.lua"
        lua_path.write_bytes(
            b'-- user lua\nhl.env("QT_QPA_PLATFORMTHEME", "gtk")\n'
            b'-- hl.env("KDE_SESSION_VERSION", "5")\n'
        )
        original_lua = lua_path.read_bytes()
        lua = deploy.hyprland_lua_target(self.env)
        with patch.object(deploy, "_detect_theme_env", return_value=THEME_ENV):
            lua.enable(self.source, self.version)
        text = lua_path.read_text(encoding="utf-8")
        block = text.split("-- >>> ananta-hyprland >>>")[1]
        self.assertNotIn('hl.env("QT_QPA_PLATFORMTHEME"', block)
        self.assertIn('hl.env("KDE_SESSION_VERSION", "6")', block)
        self.assertIn('hl.env("XDG_MENU_PREFIX", "plasma-")', block)
        self.assertTrue(lua.disable())
        self.assertEqual(lua_path.read_bytes(), original_lua)

    def test_theme_env_helpers_ignore_comments(self):
        conf = b"# env = COMMENTED,x\nenv = QT_QPA_PLATFORMTHEME,kde\n  env=KDE_SESSION_VERSION,6\n"
        self.assertEqual(
            deploy._extract_existing_env_vars(conf),
            {"QT_QPA_PLATFORMTHEME", "KDE_SESSION_VERSION"},
        )
        lua = (
            b'hl.env("QT_QPA_PLATFORMTHEME", "kde")\n'
            b"-- hl.env('KDE_SESSION_VERSION', '5')\n"
            b"hl.env( 'XDG_MENU_PREFIX' , 'plasma-')\n"
        )
        self.assertEqual(
            deploy._extract_existing_lua_env_vars(lua),
            {"QT_QPA_PLATFORMTHEME", "XDG_MENU_PREFIX"},
        )

    def test_standalone_status_flags_missing_theme_env_but_accepts_user_or_block(self):
        with patch.object(deploy, "_detect_theme_env", return_value=THEME_ENV):
            lua_path = self.root / ".config/hypr/hyprland.lua"
            lua_path.parent.mkdir(parents=True, mode=0o700)
            self._write_unit(self.version)
            lua = deploy.hyprland_lua_target(self.env)
            fresh_block = lua.render_block(existing_binds={((), "super_l")},
                                           theme_env=THEME_ENV)
            self.assertIn(b'hl.env("QT_QPA_PLATFORMTHEME", "kde")', fresh_block)
            lua_path.write_bytes(b"-- user\n" + fresh_block)
            self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")

            legacy_block = b"\n".join(
                line for line in fresh_block.splitlines()
                if b'hl.env("QT_QPA_PLATFORMTHEME"' not in line
            ) + b"\n"
            lua_path.write_bytes(b"-- user\n" + legacy_block)
            self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "lua")

            lua_path.write_bytes(
                b'-- user\nhl.env("QT_QPA_PLATFORMTHEME", "kde")\n' + legacy_block
            )
            self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")

            lua_path.write_bytes(
                b'-- user\nhl.env("QT_QPA_PLATFORMTHEME", "kde")\n'
                + fresh_block.replace(
                    b'hl.env("QT_QPA_PLATFORMTHEME", "kde")\n', b""
                )
            )
            self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")

            lua_path.unlink()
            conf_path = self.root / ".config/hypr/hyprland.conf"
            conf = deploy.hyprland_conf_target(self.env)
            fresh_conf = conf.render_block(existing_binds={((), "super_l")},
                                           theme_env=THEME_ENV)
            self.assertIn(b"env = QT_QPA_PLATFORMTHEME,kde\n", fresh_conf)
            legacy_conf = b"\n".join(
                line for line in fresh_conf.splitlines()
                if b"env = QT_QPA_PLATFORMTHEME,kde" not in line
            ) + b"\n"
            conf_path.write_bytes(
                b"# user\nbindr = , Super_L, global, quickshell:mine\n" + legacy_conf)
            self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "conf")
            conf_path.write_bytes(
                b"# user\nbindr = , Super_L, global, quickshell:mine\n"
                b"env = QT_QPA_PLATFORMTHEME,gtk\n" + legacy_conf
            )
            self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")

    @unittest.skipUnless(shutil.which("Hyprland"), "Hyprland unavailable")
    def test_hyprland_lua_with_theme_env_passes_compositor_verification(self):
        lua = self.root / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True, mode=0o700)
        lua.write_bytes(b"-- minimal config\nhl.config({ general = { gaps_in = 5 } })\n")
        with patch.object(deploy, "_detect_theme_env", return_value=THEME_ENV):
            target = deploy.hyprland_lua_target(self.env)
            target.enable(self.source, self.version)
        self.assertIn(b'hl.env("QT_QPA_PLATFORMTHEME", "kde")', lua.read_bytes())
        runtime = self.root / "runtime"
        runtime.mkdir(mode=0o700)
        hyprland = shutil.which("Hyprland")
        result = subprocess.run(
            [hyprland, "--verify-config", "--config", str(lua)],
            capture_output=True, text=True, timeout=30,
            env={
                "HOME": str(self.root),
                "XDG_RUNTIME_DIR": str(runtime),
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            },
        )
        combined = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, combined)
        self.assertIn("config ok", combined)

    def test_standalone_status_is_read_only_without_config(self):
        self.assertFalse((self.root / ".config").exists())
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")
        self.assertFalse((self.root / ".config").exists())
        self.assertEqual(deploy.standalone_autostart_status({}, self.version), "")
        self.assertEqual(
            deploy.standalone_autostart_status({"HOME": str(self.root / "missing")}, self.version), ""
        )

    def test_standalone_status_reports_old_lua_pin_and_tampered_unit(self):
        lua = self.root / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True, mode=0o700)
        lua.write_bytes(b"-- lua\nhl.config({ general = { gaps_in = 5 } })\n")
        unit = self._write_unit(self.version, hardware=True)
        unit.activation.parent.mkdir(parents=True, mode=0o700)
        unit.activation.symlink_to("../" + deploy.SYSTEMD_UNIT_NAME)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "lua")

        valid = unit.path.read_bytes()
        unit.path.write_bytes(valid + b"# tampered\n")
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "unknown")
        unit.path.write_bytes(valid)

        unit.activation.unlink()
        self._write_unit("b" * 64, hardware=True)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "pin")

    def test_standalone_status_rechecks_each_free_super_alias(self):
        conf = self.root / ".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True, mode=0o700)
        self._write_unit(self.version, hardware=True)
        old_block = self._old_conf_block()
        conf.write_bytes(b"# personal\n" + old_block)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "conf")

        one_alias_block = b"".join(
            line for line in deploy.hyprland_conf_target(self.env).render_block().splitlines(keepends=True)
            if b"bindr = SUPER, Super_R, global, quickshell:launcherToggle" not in line
        )
        conf.write_bytes(b"# personal\n" + one_alias_block)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "conf")

        conf.write_bytes(b"# personal\nbindr = , Super_L, global, quickshell:mine\n" + old_block)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "conf")
        conf.write_bytes(
            b"# personal\nbindr = , Super_L, global, quickshell:mine\n"
            b"bindr = , Super_R, global, quickshell:mine\n" + old_block
        )
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")

    def test_standalone_status_is_empty_in_legacy_execs_mode(self):
        execs = self._legacy_execs()
        deploy.enable(self.env, self.source, self.version)
        self.assertIn(deploy.LOCATION, execs.read_bytes())
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")

    def test_repair_migrates_systemd_only_lua_and_preserves_brilho(self):
        lua = self.root / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True, mode=0o700)
        original = b"-- user lua\nhl.config({ general = { gaps_in = 5 } })\n"
        lua.write_bytes(original)
        unit = deploy.systemd_unit_target(self.env)
        unit.enable(self.source, self.version, hardware=True)
        self.assertTrue(os.path.lexists(unit.activation))
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "lua")

        self.assertEqual(
            deploy.repair_standalone(self.env, self.source, self.version), "hyprland.lua"
        )
        self.assertFalse(os.path.lexists(unit.activation))
        content = lua.read_bytes()
        self.assertTrue(content.startswith(original))
        self.assertEqual(content.count(deploy.HYPRLAND_LUA_BLOCK_START), 1)
        self.assertIn(deploy.HYPRLAND_LUA_BLOCK_END, content)
        text = unit.path.read_text(encoding="utf-8")
        self.assertIn(f"/releases/{self.version}/ananta-hyprland\" _session --brilho\n", text)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")

    def test_repair_upgrades_old_18_bind_conf_and_preserves_brilho(self):
        conf = self.root / ".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True, mode=0o700)
        conf.write_bytes(b"# personal\n" + self._old_conf_block())
        old_pin = "a" * 64
        self._write_unit(old_pin, hardware=True)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "conf")

        self.assertEqual(
            deploy.repair_standalone(self.env, self.source, self.version), "hyprland.conf"
        )
        modified = conf.read_bytes()
        self.assertTrue(modified.startswith(b"# personal\n"))
        self.assertIn(b"bindr = SUPER, Super_L, global, quickshell:launcherToggle\n", modified)
        self.assertIn(b"bindr = SUPER, Super_R, global, quickshell:launcherToggle\n", modified)
        self.assertEqual(modified.count(b", global, quickshell:"), 20)
        unit_text = deploy.systemd_unit_target(self.env).path.read_text(encoding="utf-8")
        self.assertIn(f"/releases/{self.version}/ananta-hyprland\" _session --brilho\n", unit_text)
        self.assertNotIn(old_pin, unit_text)

    def test_repair_returns_empty_without_creating_files_when_disabled(self):
        self.assertEqual(deploy.repair_standalone(self.env, self.source, self.version), "")
        self.assertFalse((self.root / ".config").exists())
        self.assertFalse((self.root / ".local/share/ananta/hyprland/releases").exists())

    def test_repair_rejects_tampered_unit(self):
        unit = self._write_unit(self.version, hardware=True)
        tampered = unit.path.read_bytes() + b"# unexpected\n"
        unit.path.write_bytes(tampered)
        with self.assertRaises(deploy.Conflict):
            deploy.repair_standalone(self.env, self.source, self.version)
        self.assertEqual(unit.path.read_bytes(), tampered)

    def test_repair_rejects_active_legacy_execs_mode(self):
        execs = self._legacy_execs()
        deploy.enable(self.env, self.source, self.version)
        managed = execs.read_bytes()
        with self.assertRaisesRegex(deploy.Conflict, "reparar o modo independente"):
            deploy.repair_standalone(self.env, self.source, self.version)
        self.assertEqual(execs.read_bytes(), managed)
        self.assertFalse(deploy.systemd_unit_target(self.env).path.exists())

    def test_systemd_blocks_export_dbus_and_kwallet_session_env(self):
        conf = deploy.hyprland_conf_target(self.env).render_block().decode("utf-8")
        lua = deploy.hyprland_lua_target(self.env).render_block().decode("utf-8")
        for block in (conf, lua):
            self.assertIn("dbus-update-activation-environment --systemd", block)
            self.assertIn("PAM_KWALLET5_LOGIN", block)
            self.assertIn("systemctl --user import-environment", block)
            self.assertIn("systemctl --user daemon-reload", block)
            self.assertIn("systemctl --user start ananta-hyprland.service", block)

    def test_standalone_status_flags_blocks_without_dbus_and_kwallet_env(self):
        lua = self.root / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True, mode=0o700)
        self._write_unit(self.version)
        lua_target = deploy.hyprland_lua_target(self.env)
        fresh_block = lua_target.render_block(existing_binds={((), "super_l")})
        self.assertIn(b"dbus-update-activation-environment --systemd", fresh_block)
        lua.write_bytes(b"-- user\n" + fresh_block)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")
        old_block = b"\n".join(
            line for line in fresh_block.splitlines()
            if b"dbus-update-activation-environment" not in line
        ) + b"\n"
        lua.write_bytes(b"-- user\n" + old_block)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "lua")
        no_pam = fresh_block.replace(b" PAM_KWALLET5_LOGIN", b"")
        lua.write_bytes(b"-- user\n" + no_pam)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "lua")

        lua.unlink()
        conf = self.root / ".config/hypr/hyprland.conf"
        conf_target = deploy.hyprland_conf_target(self.env)
        fresh_conf = conf_target.render_block(existing_binds={((), "super_l")})
        self.assertIn(b"dbus-update-activation-environment --systemd", fresh_conf)
        user_prefix = b"# user\nbindr = , Super_L, global, quickshell:mine\n"
        conf.write_bytes(user_prefix + fresh_conf)
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "")
        conf.write_bytes(user_prefix + fresh_conf.replace(b" PAM_KWALLET5_LOGIN", b""))
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "conf")
        conf.write_bytes(
            user_prefix
            + b"\n".join(
                line for line in fresh_conf.splitlines()
                if b"dbus-update-activation-environment" not in line
            )
            + b"\n"
        )
        self.assertEqual(deploy.standalone_autostart_status(self.env, self.version), "conf")

    def test_seed_hyprland_config_prefers_lua_and_comments_conf_autogenerated(self):
        fresh_root = self.root / "fresh-home"
        fresh_root.mkdir(mode=0o700)
        lua_dir = self.root / "tpl-lua"
        conf_dir = self.root / "tpl-conf"
        lua_dir.mkdir(mode=0o700)
        conf_dir.mkdir(mode=0o700)
        (conf_dir / "hyprland.conf").write_text(
            "autogenerated = 1\nmonitor=,preferred,auto,1\n", encoding="utf-8"
        )
        (lua_dir / "hyprland.lua").write_text("-- stock lua\n", encoding="utf-8")
        seeded = deploy.seed_hyprland_config(
            {"HOME": str(fresh_root)},
            template_dirs=(conf_dir, lua_dir),
            trusted_uid=os.getuid(),
        )
        self.assertEqual(seeded, fresh_root / ".config/hypr/hyprland.lua")
        self.assertEqual(seeded.read_bytes(), b"-- stock lua\n")
        self.assertEqual(seeded.stat().st_mode & 0o777, 0o644)
        self.assertEqual((fresh_root / ".config/hypr").stat().st_mode & 0o777, 0o700)

        conf_only = self.root / "fresh-conf"
        conf_only.mkdir(mode=0o700)
        seeded_conf = deploy.seed_hyprland_config(
            {"HOME": str(conf_only)},
            template_dirs=(conf_dir,),
            trusted_uid=os.getuid(),
        )
        self.assertEqual(seeded_conf, conf_only / ".config/hypr/hyprland.conf")
        self.assertEqual(
            seeded_conf.read_bytes(),
            b"# autogenerated = 1\nmonitor=,preferred,auto,1\n",
        )

        existing = self.root / "existing"
        existing.mkdir(mode=0o700)
        (existing / ".config/hypr").mkdir(parents=True, mode=0o700)
        (existing / ".config/hypr/hyprland.conf").write_bytes(b"# mine\n")
        self.assertIsNone(deploy.seed_hyprland_config(
            {"HOME": str(existing)},
            template_dirs=(lua_dir,),
            trusted_uid=os.getuid(),
        ))
        self.assertEqual((existing / ".config/hypr/hyprland.conf").read_bytes(), b"# mine\n")
        self.assertFalse((existing / ".config/hypr/hyprland.lua").exists())

    def test_seed_hyprland_config_rejects_untrusted_templates(self):
        template = self.root / "untrusted"
        template.mkdir(mode=0o700)
        lua = template / "hyprland.lua"
        lua.write_text("-- stock\n", encoding="utf-8")
        fresh = self.root / "reject-uid"
        fresh.mkdir(mode=0o700)
        self.assertIsNone(deploy.seed_hyprland_config(
            {"HOME": str(fresh)},
            template_dirs=(template,),
            trusted_uid=os.getuid() + 1,
        ))
        self.assertFalse((fresh / ".config").exists())

        real = self.root / "real.lua"
        real.write_text("-- real\n", encoding="utf-8")
        lua.unlink()
        lua.symlink_to(real)
        fresh2 = self.root / "reject-symlink"
        fresh2.mkdir(mode=0o700)
        self.assertIsNone(deploy.seed_hyprland_config(
            {"HOME": str(fresh2)},
            template_dirs=(template,),
            trusted_uid=os.getuid(),
        ))
        self.assertFalse((fresh2 / ".config").exists())

        lua.unlink()
        lua.write_text("-- writable\n", encoding="utf-8")
        lua.chmod(0o664)
        fresh3 = self.root / "reject-mode"
        fresh3.mkdir(mode=0o700)
        self.assertIsNone(deploy.seed_hyprland_config(
            {"HOME": str(fresh3)},
            template_dirs=(template,),
            trusted_uid=os.getuid(),
        ))
        self.assertFalse((fresh3 / ".config").exists())

        lua.chmod(0o644)
        lua.write_bytes(b"-- stock\0bad\n")
        fresh4 = self.root / "reject-nul"
        fresh4.mkdir(mode=0o700)
        self.assertIsNone(deploy.seed_hyprland_config(
            {"HOME": str(fresh4)},
            template_dirs=(template,),
            trusted_uid=os.getuid(),
        ))
        self.assertFalse((fresh4 / ".config").exists())

        lua.unlink()
        lua.mkdir(mode=0o700)
        fresh5 = self.root / "reject-dir"
        fresh5.mkdir(mode=0o700)
        self.assertIsNone(deploy.seed_hyprland_config(
            {"HOME": str(fresh5)},
            template_dirs=(template,),
            trusted_uid=os.getuid(),
        ))
        self.assertFalse((fresh5 / ".config").exists())

    def test_has_end4_startup_reads_execs_lua_without_creating_dirs(self):
        execs = self._legacy_execs()
        original = execs.read_bytes()
        self.assertTrue(deploy.has_end4_startup(self.env))
        self.assertEqual(execs.read_bytes(), original)
        fresh = self.root / "fresh-read-only"
        fresh.mkdir(mode=0o700)
        self.assertFalse(deploy.has_end4_startup({"HOME": str(fresh)}))
        self.assertFalse((fresh / ".config").exists())
        self.assertFalse(deploy.has_end4_startup({"HOME": str(self.root / "missing")}))
        self.assertFalse(deploy.has_end4_startup({}))
        legacy_execs = self.root / "legacy"
        legacy_execs.mkdir(mode=0o700)
        path = legacy_execs / ".config/hypr/hyprland/execs.lua"
        path.parent.mkdir(parents=True, mode=0o700)
        path.write_bytes(
            b'hl.exec_cmd("' + deploy.LOCATION + b"0" * 64 + b'/ananta-hyprland\\" _login")\n'
        )
        self.assertTrue(deploy.has_end4_startup({"HOME": str(legacy_execs)}))

    @unittest.skipUnless(
        shutil.which("Hyprland") and Path("/usr/share/hypr/hyprland.lua").is_file(),
        "Hyprland stock template unavailable",
    )
    def test_seeded_stock_lua_with_ananta_passes_hyprland_verify_config(self):
        stock = Path("/usr/share/hypr/hyprland.lua")
        if stock.stat().st_uid != 0:
            self.skipTest("stock template is not root-owned")
        fresh = self.root / "seeded-real"
        fresh.mkdir(mode=0o700)
        env = {"HOME": str(fresh)}
        seeded = deploy.seed_hyprland_config(
            env, template_dirs=deploy.HYPRLAND_TEMPLATE_DIRS, trusted_uid=0
        )
        self.assertEqual(seeded, fresh / ".config/hypr/hyprland.lua")
        deploy.hyprland_lua_target(env).enable(self.source, self.version)
        runtime = fresh / "runtime"
        runtime.mkdir(mode=0o700)
        hyprland = shutil.which("Hyprland")
        result = subprocess.run(
            [hyprland, "--verify-config", "--config", str(seeded)],
            capture_output=True, text=True, timeout=30,
            env={
                "HOME": str(fresh),
                "XDG_RUNTIME_DIR": str(runtime),
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            },
        )
        combined = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, combined)
        self.assertIn("config ok", combined)


if __name__ == "__main__":
    unittest.main()
