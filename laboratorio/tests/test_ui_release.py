"""No display, login or compositor: private bundles and a negative gate on actual sources."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(LAB.parent / "sessao"))
import instalar
import release_bundle as bundle


class UiTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()
        self.releases=self.home/"releases"
        self.releases.mkdir()
        self.jay=self.home/"fake/bin/jay"
        self.jay.parent.mkdir(parents=True)
        self.jay.write_text("fixture")
        self.folder=self.home/"source/laboratorio"
        self.folder.mkdir(parents=True)
        for file in ("QuickControls.qml","shell.qml","DesktopRuntime.qml","SessionGuard.qml",
                     "LocalState.qml","session.py","bindings.py","Translations.js","jay.json"):
            (self.folder/file).write_text("A")
        self.base=self.stage()

    def stage(self):
        temp=self.home/"package"
        with patch.object(instalar,"HERE", self.folder.parent/"sessao"):
            digest=instalar.stage(temp,self.jay)
        path=self.releases/digest[:16]
        temp.rename(path)
        link=self.home/"pin"
        link.symlink_to(path.relative_to(self.home))
        link.replace(self.home/"current")
        return path

    def test_real_package_blocks_live_ui_but_keeps_next_login_rollback(self):
        """Jay changes take effect on the next login. A live swap must be refused."""
        prefix=self.home/"pilot"
        store=prefix/"candidates"
        releases=prefix/"releases"
        store.mkdir(parents=True)
        releases.mkdir()
        # Stage copies an inert stand-in for the manifest only. Never execute
        # the stand-in, logout command, login launcher or any UI in this test.
        with patch.object(instalar.subprocess,"run",side_effect=AssertionError("no commands allowed")):
            a=instalar.stage(prefix/"origin",self.jay)
            pinned=releases/a[:16]
            (prefix/"origin").rename(pinned)
            (prefix/"current").symlink_to(pinned.relative_to(prefix))
            self.assertEqual(instalar.current(prefix),a)
            self.assertFalse((pinned/"laboratorio/tests").exists())
            self.assertEqual((pinned/"laboratorio/shell.qml").read_bytes(),(LAB/"shell.qml").read_bytes())
            # Build a distinct, otherwise hot-eligible B: only a radial label.
            draft=prefix/"draft"
            shutil.copytree(pinned/"laboratorio",draft/"laboratorio")
            for name in instalar.RELEASE_FILES:
                self.assertEqual((pinned/name).read_bytes(), (LAB.parent/name).read_bytes())
                (draft/name).parent.mkdir(exist_ok=True)
                shutil.copyfile(pinned/name, draft/name)
            radial=draft/"laboratorio/RadialMenu.qml"
            src=radial.read_text()
            token=": ring.centerTitle\n"
            self.assertEqual(src.count(token),1)
            radial.write_text(src.replace(token,': ring.centerTitle+" · B"\n'))
            with patch.object(instalar,"HERE",draft/"sessao"):
                b=instalar.stage(prefix/"candidate",self.jay)
            (prefix/"candidate").rename(store/b)
            before,after=bundle.files(pinned),bundle.files(store/b)
            self.assertEqual(before.keys(),after.keys())
            self.assertEqual([k for k in before if before[k]!=after[k]],["laboratorio/RadialMenu.qml"])
            instalar.select_release(prefix,b,a,candidates=store)
            self.assertEqual((instalar.current(prefix),instalar.previous(prefix,b)),(b,a))
            try:
                with self.assertRaisesRegex(ValueError,"^missing-ui$"):
                    bundle.select_ui(pinned,"current")
                self.assertEqual(bundle.verify(pinned),a)
                print("[blocked] Production tree in private prefix: no DesktopRuntime; no live UI swap.",flush=True)
            finally:
                instalar.select_release(prefix,a,b)
            self.assertEqual((instalar.current(prefix),instalar.previous(prefix,a)),(a,b))

    def test_verified_ui_returns_immutable_url_not_current(self):
        for file in ("QuickControls.qml","Translations.js"):
            (self.folder/file).write_text("B")
        b=self.stage()
        data=bundle.select_ui(self.base,"current")
        self.assertEqual(data["url"],(b/"laboratorio/DesktopRuntime.qml").as_uri())
        self.assertNotIn("current",data["url"])
        self.assertEqual(data["sha"], bundle.verify(b))
        self.assertEqual(bundle.select_ui(self.base,data["origin"])["url"],(self.base/"laboratorio/DesktopRuntime.qml").as_uri())

    def test_native_and_guard_changes_wait_for_login(self):
        for name in ("bindings.py","jay.json","DesktopRuntime.qml","SessionGuard.qml","shell.qml","LocalState.qml",
                     "CompositorSettings.qml","DesktopTools.qml","NewWidget.qml","LockView.qml","ClipHistory.qml",
                     "SessionExit.qml","session_exit.py","session.py","power_actions.py"):
            with self.subTest(name=name):
                file=self.folder/name
                file.write_text("different")
                self.stage()
                with self.assertRaisesRegex(ValueError,"login-required"):
                    bundle.select_ui(self.base,"current")
                file.write_text("A")
        self.jay.write_text("replaced")
        self.stage()
        with self.assertRaisesRegex(ValueError,"login-required"):
            bundle.select_ui(self.base,"current")

    def test_tamper_and_path_escape_fail_closed(self):
        for requested in ("/tmp","../../x","abcd","ejemplo","a"*15,"current/../../../x"):
            with self.subTest(requested=requested), self.assertRaises(ValueError):
                bundle.select_ui(self.base,requested)
        (self.folder/"QuickControls.qml").write_text("B")
        other=self.stage()
        (other/"laboratorio/QuickControls.qml").write_text("changed after staging")
        with self.assertRaises(ValueError):
            bundle.select_ui(self.base,"current")
        pointer=self.home/"current"
        pointer.unlink()
        pointer.symlink_to("../releases/"+self.base.name)
        with self.assertRaises(ValueError):
            bundle.select_ui(self.base,"current")

    def test_private_eis_rejects_all_other_roots_before_connect(self):
        import atalhos_jay as test
        with patch.object(test.socket,"socket") as connect:
            for root in (self.home,Path("/tmp"), self.home/"validar-jay-test"):
                with self.assertRaises(Exception):
                    with test.keyboard(root,{},None,None):
                        self.fail("opened non-guest input")
            connect.assert_not_called()

    def test_entrypoint_and_private_toml_without_jay_or_qs(self):
        import atalhos_jay as test
        import validar_jay as lab
        import bindings
        import jay_config as config
        # A disposable root with the same shape as the graphical harness.
        with tempfile.TemporaryDirectory(prefix="validar-jay-",dir="/tmp") as directory:
            root=Path(directory)
            copy=root/"copia/laboratorio"
            shutil.copytree(LAB,copy,ignore=shutil.ignore_patterns("__pycache__"))
            lab.instrumentar(copy,root)
            # The --preparar subprocess only writes a document. No executable
            # is launched from this generated rule in the unit test.
            with (copy/"binaries.py").open("a") as file:
                file.write('\n_original = resolve\ndef resolve(name, **opts):\n'
                           '    return "/test/qs" if name == "qs" else _original(name, **opts)\n')
            env=lab.montar_ambiente(root,str(self.jay),"/usr/bin/qs")
            path=root/"jay-config/config.toml"
            path.parent.mkdir(mode=0o700)
            with patch.dict(os.environ,{"VALIDAR_JAY_BIN":str(self.jay)}):
                target=test.preparar(path,copy,root,env)
            doc=config._parse(path.read_bytes())
            startup=doc["on-graphics-initialized"][1]["exec"]
            self.assertEqual(startup["args"],["-n","-p",str(target)])
            self.assertEqual(doc["clients"][0]["match"]["exe"], "/test/qs")
            self.assertNotIn("session-lock",doc["clients"][0]["capabilities"])
            self.assertTrue(doc["libei"]["enable-socket"])
            standard = config._parse((root/"state/jay-preview/config.toml").read_bytes())
            self.assertNotIn("libei",standard)
            self.assertEqual(doc["actions"]["mafu-clipboard"]["exec"]["args"][1],str(target))
            self.assertEqual(startup["env"]["ANANTA_GRIM"],"/usr/bin/false")
            self.assertNotIn("ANANTA_SESSION_PID",startup["env"])
            self.assertEqual(doc["actions"]["mafu-recovery"]["exec"]["prog"], "/usr/bin/touch")
            self.assertEqual(doc["shortcuts"]["logo-v"],"$mafu-clipboard")
            self.assertEqual(doc["shortcuts"]["logo-shift-v"],"$mafu-notices")
            self.assertEqual(doc["shortcuts"]["logo-shift-s"],"$mafu-region")
            self.assertNotIn("ctrl-shift-s",doc["shortcuts"])
            for key, arg in (("mafu-next","proxima"),("mafu-previous","anterior")):
                route=doc["actions"][key][-1]["exec"]["args"]
                self.assertEqual(route[1],str(target))
                self.assertEqual(route[-2],arg)
            if (target/"DesktopRuntime.qml").exists():
                mark=bundle.select_ui(target.parent,(root/"private-ui/B").read_text())
                self.assertNotEqual(mark["sha"],mark["origin"])
            else:
                self.assertFalse((root/"private-ui/B").exists())

    def test_readmes_drop_windows_roadmap_and_document_windows81_theme(self):
        pt = (LAB.parent / "README.pt-BR.md").read_text(encoding="utf-8")
        en = (LAB.parent / "README.md").read_text(encoding="utf-8")
        for text in (pt, en):
            self.assertNotIn("### 2.5. Ananta", text)
            self.assertNotIn("Ananta para Windows", text)
            self.assertNotIn("Ananta for Windows", text)
            self.assertNotIn("quickshell-windows", text)
            self.assertIn("Windows 8.1 Revamped", text)
            self.assertIn("#eef2f6", text)
            self.assertIn("#14181f", text)
            self.assertIn("python3 testar-portabilidade.py contrato --puro", text)
        self.assertIn("Metro + Fluent", pt)
        self.assertIn("Metro + Fluent", en)

    def test_readmes_mark_jay_legacy_and_drop_recommended_with_jay(self):
        pt = (LAB.parent / "README.pt-BR.md").read_text(encoding="utf-8")
        en = (LAB.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("descontinuada", pt)
        self.assertIn("deprecated", en)
        for text in (pt, en):
            self.assertNotIn("| `./install --with-jay` |", text)
        self.assertNotIn("## Teste em uma janela", pt)
        self.assertNotIn("## Try it in a window", en)
        self.assertIn("- [x] **Congelar e marcar como legado:**", pt)
        self.assertIn("- [x] **Freeze and mark legacy:**", en)

    def test_readmes_document_ananta_paths_and_stage2_done(self):
        pt = (LAB.parent / "README.pt-BR.md").read_text(encoding="utf-8")
        en = (LAB.parent / "README.md").read_text(encoding="utf-8")
        for text in (pt, en):
            self.assertIn("~/.local/state/ananta/editor/", text)
            self.assertIn("~/.cache/ananta/preview/dashboard.html", text)
        self.assertIn("- [x] **Desacoplar código e caminhos compartilhados:**", pt)
        self.assertIn("- [x] **Decouple shared code and paths:**", en)
