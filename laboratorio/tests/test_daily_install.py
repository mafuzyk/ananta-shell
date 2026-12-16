"""Rehearse end4 startup edits only in synthetic home and configuration trees."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import daily_install as deploy


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"home com espaço"
        self.env={"HOME":str(self.root)}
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
        self.assertEqual(modified.count(b", global, quickshell:"),18)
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
        self.assertIn(b"XDG_CONFIG_HOME XDG_STATE_HOME XDG_DATA_HOME XDG_CACHE_HOME",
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
        self.assertEqual(modified.count(b", global, quickshell:"),15)

        # Re-enabling preserves the no-trailing-newline restoration.
        target.enable(self.source,self.version,keybinds=True,use_systemd=True)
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


if __name__=="__main__":
    unittest.main()
