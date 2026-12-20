"""Local lab admission and copy tests. No compositor or graphics device is opened."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import validar_hyprland as lab

spec = importlib.util.spec_from_file_location("portability", TESTS.parents[1]/"testar-portabilidade.py")
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)


class HyprlandLab(unittest.TestCase):
    def test_no_device_default_and_no_capture_implicit(self):
        for args in (["hyprland-video"],["hyprland-video","--render-node","/dev/dri/card0"],
                     ["hyprland-daily"],["hyprland-daily","--render-node","/dev/dri/renderD129"],
                     ["hyprland-ux"],["hyprland-ux","--render-node","/dev/dri/card0"],
                     ["hyprland-ux","--render-node","/dev/dri/renderD128","--jay","/bin/false"],
                     ["hyprland-daily","--render-node","/dev/dri/renderD128","--jay","/bin/false"],
                     ["hyprland-delta"],["hyprland-delta","--render-node","/dev/dri/renderD129"],
                     ["hyprland-delta","--render-node","/dev/dri/renderD128","--jay","/bin/false"],
                     ["hyprland-real"], ["todos","--capturas","shots"],
                     ["hyprland","--render-node","/dev/dri/renderD128"],
                     ["icons","--render-node","/dev/dri/renderD128"],
                     ["updates","--render-node","/dev/dri/renderD128"],
                     ["editor","--capturas","shots"]):
            with self.subTest(args=args), patch.object(sys,"argv",["test",*args]), \
                    patch.object(entry.subprocess,"run") as start, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ex:
                    entry.main()
                self.assertEqual(ex.exception.code,2)
                start.assert_not_called()

    def test_daily_uses_unmodified_ui_and_must_be_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            app=Path(temp)/"stage"
            lab.inject(app,daily=True)
            for src in ("daily_session.py","shell.qml","DesktopTools.qml","SessionGuard.qml"):
                self.assertEqual((app/"laboratorio"/src).read_bytes(),(lab.LAB/src).read_bytes())
            self.assertNotIn("hyprland-daily",entry.UI)
            self.assertIn("hyprland-daily",entry.STOCK)
            self.assertEqual(entry.MODES["hyprland-daily"],(896,128))

    def test_other_devices_refused_before_lookup(self):
        with patch.object(Path,"lstat",side_effect=AssertionError("unexpected file lookup")):
            for name in ("",None,"/dev/dri/card1","/dev/input/event3","renderD128","/tmp/renderD128",
                         "/dev/dri/../dri/renderD128","/dev/dri/renderD128/","/dev/dri/renderD１２８"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    lab.gpu_args(name)

    def test_reject_symlink_and_mismatched_device_numbers(self):
        for mode,major,minor in [(stat.S_IFLNK,226,128),(stat.S_IFREG,226,128),(stat.S_IFCHR,1,128),
                                  (stat.S_IFCHR,226,1),(stat.S_IFCHR,226,192),(stat.S_IFCHR,226,129)]:
            info = SimpleNamespace(st_mode=mode,st_rdev=os.makedev(major,minor))
            with patch.object(Path,"lstat",return_value=info), \
                    patch.object(Path,"resolve",side_effect=AssertionError("unexpected resolution")), \
                    self.subTest(mode=mode,major=major,minor=minor), self.assertRaises(ValueError):
                lab.gpu_args("/dev/dri/renderD128")

    def test_unprivileged_modes_never_start_real_hyprland(self):
        with tempfile.NamedTemporaryFile() as lock, patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry,"check_host_usr") as verify_host, \
                patch.object(entry,"safety"), patch.object(entry.time,"sleep"), \
                patch.object(entry.subprocess,"run",return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(sys,"argv",["test","todos","--jay","/usr/bin/true"]):
            entry.main()
        modes=[call.args[0][call.args[0].index("--isolado")-1] for call in run.call_args_list]
        self.assertEqual(modes,["contrato","interface","editor","jay","hyprland"])
        self.assertEqual([call.args[0] for call in verify_host.call_args_list], [("qrencode",),("qs",),("busctl",)])
        for call in run.call_args_list:
            self.assertNotIn("--render-node",call.args[0])
            self.assertIn("PrivateDevices=yes",call.args[0])
            self.assertNotIn("BindPaths=/dev/dri/renderD128",call.args[0])

    def test_preferences_suites_never_mount_devices_or_enable_network(self):
        for mode in ("icons","updates"):
            with self.subTest(mode=mode):
                self._assert_local_only(mode)

    def _assert_local_only(self, mode):
        with tempfile.NamedTemporaryFile() as lock, patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry,"safety"), patch.object(entry.time,"sleep"), \
                patch.object(entry.subprocess,"run",return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(sys,"argv",["test",mode]):
            entry.main()
        run.assert_called_once()
        cmd=run.call_args.args[0]
        for setting in ("PrivateDevices=yes","PrivateTmp=yes","MemoryMax=224M","TasksMax=48",
                        "MemorySwapMax=0","CPUQuota=100%","RestrictAddressFamilies=AF_UNIX"):
            self.assertIn(setting,cmd)
        self.assertFalse(any(item.startswith("BindPaths=") for item in cmd))
        self.assertNotIn("--render-node",cmd)

    def test_jay_render_only_uses_the_private_device_tree(self):
        args=["test","jay","--jay","/usr/bin/true","--render-node","/dev/dri/renderD128"]
        with tempfile.NamedTemporaryFile() as lock, patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry,"check_host_usr") as verify_host, \
                patch.object(entry,"safety"), patch.object(entry.time,"sleep"), \
                patch.object(entry.subprocess,"run",return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(sys,"argv",args):
            entry.main()
        verify_host.assert_called_once_with(("qs",))
        command=run.call_args.args[0]
        for option in ("PrivateDevices=yes","BindPaths=/dev/dri/renderD128","MemoryMax=960M","MemorySwapMax=0","CPUQuota=100%","TasksMax=128"):
            self.assertIn(option,command)
        self.assertNotIn("/dev/dri/card0",command)
        with patch.object(sys,"argv",args[:-1]+["/dev/dri/card0"]), \
                patch.object(entry.subprocess,"run") as start,contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                entry.main()
            start.assert_not_called()

    def test_opt_in_delta_is_one_limited_guest(self):
        args=["test","hyprland-delta","--render-node","/dev/dri/renderD128"]
        with tempfile.NamedTemporaryFile() as lock, patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry,"check_host_usr") as check_host, \
                patch.object(entry,"safety"), patch.object(entry.time,"sleep"), \
                patch.object(entry.subprocess,"run",return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(sys,"argv",args):
            entry.main()
        check_host.assert_called_once_with()
        run.assert_called_once()
        argv=run.call_args.args[0]
        self.assertEqual(argv[-4:],["hyprland-delta","--isolado",*args[-2:]])
        for cap in ("MemoryMax=832M","MemorySwapMax=0","CPUQuota=100%","TasksMax=128",
                    "PrivateTmp=yes","NoNewPrivileges=yes","RestrictAddressFamilies=AF_UNIX AF_NETLINK"):
            self.assertIn(cap,argv)
        self.assertEqual(list(entry.commands("hyprland-delta")),[[entry.PY,"-ISB","tests/validar_hyprland.py"]])
        self.assertFalse(set(lab.DELTA_SHOTS) & set(lab.SHOTS))

    def test_ux_instrumentation_is_opt_in_and_only_in_guest(self):
        self.assertIn("hyprland-ux",entry.STOCK)
        self.assertNotIn("hyprland-ux",entry.UI)
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ("daily","ux","normal"):
                out = Path(tmp)/mode
                lab.inject(out,daily=mode=="daily",ux=mode=="ux")
                self.assertEqual('target: "ux"' in (out/"laboratorio/shell.qml").read_text(),mode=="ux")
                for file in ("ux.py","ux_services.py","tray_sample.py"):
                    self.assertEqual((out/file).exists(),mode=="ux")
        self.assertNotIn('target: "ux"',(lab.LAB/"shell.qml").read_text())

    def test_video_instrumentation_only_in_disposable_video_guest(self):
        self.assertIn("hyprland-video",entry.STOCK)
        self.assertNotIn("hyprland-video",entry.UI)
        markers={"shell.qml":'target: "film"',"FilmSurface.qml":"++surface.testFrames",
                 "LocalFilm.qml":"testDecoder: decoder.item"}
        with tempfile.TemporaryDirectory() as tmp:
            for video in (False, True):
                app=Path(tmp)/str(video)
                lab.inject(app,video=video)
                self.assertEqual((app/"wallpaper.py").exists(),video)
                for file,marker in markers.items():
                    self.assertNotIn(marker,(lab.LAB/file).read_text())
                    self.assertEqual((app/"laboratorio"/file).read_text().count(marker),int(video))

    def test_probe_only_in_disposable_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"lab"
            lab.inject(out)
            shell=lab.LAB/"shell.qml"
            self.assertNotIn('target: "lab"',shell.read_text())
            self.assertIn('target: "lab"',(out/"laboratorio/shell.qml").read_text())
            self.assertNotIn("probeOverlay",(lab.LAB/"DesktopTools.qml").read_text())
            self.assertIn("probeOverlay",(out/"laboratorio/DesktopTools.qml").read_text())
            for relative in ("SessionContext.qml", "adapters/hyprland/Adapter.qml"):
                self.assertNotIn("probeActions",(lab.LAB/relative).read_text())
                self.assertIn("function probeActions()", (out/"laboratorio"/relative).read_text())
            self.assertFalse((out/"laboratorio/tests").exists())
            self.assertTrue((out/"client/shell.qml").is_file())
            self.assertFalse(any(path.is_symlink() for path in out.rglob("*")))

    def test_pure_contract_skips_systemd_isolation_and_propagates_failure(self):
        with tempfile.NamedTemporaryFile() as lock, \
                patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry,"safety",side_effect=AssertionError("safety called")), \
                patch.object(entry,"check_host_usr",side_effect=AssertionError("host called")), \
                patch.object(entry.subprocess,"run",return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(sys,"argv",["test","contrato","--puro"]):
            entry.main()
        calls=[call.args[0] for call in run.call_args_list]
        self.assertEqual(calls,[list(command) for command in entry.commands("contrato")])
        for argv in calls:
            self.assertNotIn("/usr/bin/systemd-run",argv)
        self.assertEqual(run.call_args_list[0].kwargs["cwd"],entry.LAB)
        self.assertEqual(run.call_args_list[0].kwargs["stdin"],entry.subprocess.DEVNULL)

        with tempfile.NamedTemporaryFile() as lock, \
                patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry.subprocess,"run",side_effect=[
                    SimpleNamespace(returncode=0),SimpleNamespace(returncode=7)
                ]) as run, \
                patch.object(sys,"argv",["test","contrato","--puro"]):
            with self.assertRaises(SystemExit) as ex:
                entry.main()
        self.assertEqual(ex.exception.code,7)
        self.assertEqual(run.call_count,2)

    def test_pure_rejects_host_or_non_contract_modes(self):
        for args in (["test","interface","--puro"],
                     ["test","contrato","--puro","--render-node","/dev/dri/renderD128"],
                     ["test","contrato","--puro","--capturas","shots"]):
            with self.subTest(args=args), patch.object(sys,"argv",["test",*args]), \
                    patch.object(entry.subprocess,"run") as start, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ex:
                    entry.main()
                self.assertEqual(ex.exception.code,2)
                start.assert_not_called()

    @staticmethod
    def guest():
        guest=importlib.util.spec_from_file_location("guest",TESTS/"hyprland/guest.py")
        module=importlib.util.module_from_spec(guest)
        guest.loader.exec_module(module)
        return module

    def test_homonym_artwork_rejects_a_flat_half_after_retile(self):
        module=self.guest()
        pixels=bytearray(1920*1080*3)
        self.assertFalse(module.pair_painted(pixels))
        for y in range(1080):
            for x in (200,650,1270,1690):
                pixels[(y*1920+x)*3]=y//5
        self.assertTrue(module.pair_painted(pixels))
        for y in range(1080):
            pixels[(y*1920+650)*3]=26
        self.assertFalse(module.pair_painted(pixels))

    def test_guest_rejects_direct_execution_before_creating_a_runtime(self):
        module=self.guest()
        with patch.object(Path,"mkdir",side_effect=AssertionError("guest attempted to write")), \
                patch.object(module.sp,"Popen",side_effect=AssertionError("guest attempted to launch")), \
                self.assertRaisesRegex(RuntimeError,"Ambiente externo"):
            module.environment("/dev/dri/renderD128")


if __name__=="__main__":
    unittest.main()
