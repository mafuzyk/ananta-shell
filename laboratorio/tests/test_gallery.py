"""Cached style imports. Always use temporary files and fake network responses."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import desktop_assets as desktop
import gallery


def blob(payload):
    digest=hashlib.sha1(f"blob {len(payload)}\0".encode()+payload,usedforsecurity=False).hexdigest()
    return [len(payload),digest]


class End4Import(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pkg = "tema sólido"
        self.images = {
            "art/folha azul.png": b"opaque bytes",
            "card/preview.png": b"demo",
            "preset/config.json": json.dumps({
                "background":{"wallpaperPath":"/other-machine/folha azul.png"},
                "profile":{"avatarPicture":"/outside/passwd"},
                "bar":{"layouts":{"leftLayout":["workspaces","media"]}},
                "executable":"never", "keybinds":{"x":"discard"}
            }).encode(),
        }
        self.repo={"repo":"Blapples/wallpapers","revision":"3"*40,"author":"Test",
                   "files":{name:blob(data) for name,data in self.images.items()}}
        manifest = patch.dict(gallery.CATALOG,{self.pkg:self.repo},clear=True)
        manifest.start()
        self.addCleanup(manifest.stop)
        mock=patch.object(gallery,"urlopen",side_effect=self.fetch)
        self.fetcher=mock.start()
        self.addCleanup(mock.stop)

    def fetch(self,url,timeout):
        prefix="https://raw.githubusercontent.com/Blapples/wallpapers/"+("3"*40)+"/"
        self.assertTrue(url.startswith(prefix))
        self.assertNotIn(" ",url)
        self.assertGreater(timeout,0)
        return BytesIO(self.images[unquote(url[len(prefix):])])

    def test_catalog_without_network_then_real_blob_checks(self):
        summary,=gallery.catalog(self.root)
        self.assertNotIn("wallpaper",summary)
        self.assertEqual(summary["bytes"],sum(map(len,self.images.values())))
        self.fetcher.assert_not_called()
        gallery.install(self.pkg,self.root)
        item,=gallery.catalog(self.root)
        self.assertEqual(item["wallpaper"],str(self.root/"assets"/self.pkg/"folha azul.png"))
        self.assertEqual(item["bar"]["groups"][0],["workspaces","media"])
        self.assertEqual(item["avatar"],"")
        self.assertNotIn("keybinds",item)
        self.assertNotIn("executable",item)
        self.assertTrue(item["remote"])
        self.assertEqual(self.fetcher.call_count,3)
        gallery.install(self.pkg,self.root)
        self.assertEqual(self.fetcher.call_count,3)

    def test_truncated_project_is_never_published(self):
        self.images["art/folha azul.png"]=b"bad"
        with self.assertRaises(ValueError):
            gallery.install(self.pkg,self.root)
        self.assertFalse((self.root/(self.pkg+".json")).exists())
        self.assertNotIn("wallpaper",gallery.catalog(self.root)[0])
        self.assertFalse(any(p.name.startswith("tmp") for p in self.root.rglob("*")))

    def test_reinstall_validates_content_not_only_length(self):
        gallery.install(self.pkg,self.root)
        local=self.root/"assets"/self.pkg/"preview.png"
        local.write_bytes(b"FAKE")
        gallery.install(self.pkg,self.root)
        self.assertEqual(local.read_bytes(),b"demo")
        self.assertEqual(self.fetcher.call_count,4)

    def test_invalid_config_does_not_get_committed(self):
        self.images["preset/config.json"]=b"not-json"
        self.repo["files"]["preset/config.json"]=blob(b"not-json")
        with self.assertRaises(ValueError):
            gallery.install(self.pkg,self.root)
        self.assertFalse((self.root/(self.pkg+".json")).exists())

    def test_invalid_source_and_non_image_blocked_before_download(self):
        with self.assertRaises(KeyError):
            gallery.install("missing",self.root)
        with patch.dict(self.repo,repo="another/repository"),self.assertRaises(ValueError):
            gallery.install(self.pkg,self.root)
        with patch.dict(self.repo,revision="main"),self.assertRaises(ValueError):
            gallery.install(self.pkg,self.root)
        with self.assertRaises(ValueError):
            gallery._fetch(self.repo,"card/preview.png",self.root/"action.qml")
        self.fetcher.assert_not_called()

    def test_external_asset_directory_not_used(self):
        target=self.root/"elsewhere"
        target.mkdir()
        assets=self.root/"assets"
        assets.mkdir()
        (assets/self.pkg).symlink_to(target,target_is_directory=True)
        with self.assertRaises(ValueError):
            gallery.install(self.pkg,self.root)
        self.assertEqual(list(target.iterdir()),[])
        self.fetcher.assert_not_called()

    def test_uppercase_extensions_are_rejected_consistently(self):
        self.assertFalse(gallery._allowed("art/folha.PNG"))
        self.assertFalse(gallery._allowed("preset/config.JSON"))
        self.assertTrue(gallery._allowed("art/folha.png"))
        upper_config={"repo":"Blapples/wallpapers","revision":"3"*40,"author":"Test",
                      "files":{"preset/config.JSON":blob(b"{}"),"art/bg.png":blob(b"x")}}
        upper_asset={"repo":"Blapples/wallpapers","revision":"3"*40,"author":"Test",
                     "files":{"preset/config.json":blob(b"{}"),"art/bg.PNG":blob(b"x")}}
        self.assertFalse(gallery._valid_entry("upper-config",upper_config))
        self.assertFalse(gallery._valid_entry("upper-asset",upper_asset))
        with patch.dict(self.repo,files={"preset/config.JSON":blob(b"{}"),
                                         "art/folha azul.png":blob(b"opaque bytes")}):
            with self.assertRaises(ValueError):
                gallery.install(self.pkg,self.root)
        with self.assertRaises(ValueError):
            gallery._fetch(self.repo,"card/preview.png",self.root/"preview.PNG")
        self.fetcher.assert_not_called()

    def test_reserved_extra_index_key_is_rejected(self):
        source={"repo":"Blapples/wallpapers","revision":"3"*40,"author":"Test",
                "files":{"preset/config.json":blob(b"{}"),"art/bg.png":blob(b"x")}}
        self.assertFalse(gallery._valid_entry("catalog-extra",source))
        self.assertTrue(gallery._valid_entry("catalog-extra-theme",source))
        extra=self.root/"catalog-extra.json"
        extra.write_text(json.dumps({"catalog-extra":source}),encoding="utf-8")
        self.assertNotIn("catalog-extra",gallery._load_extra(self.root))
        with self.assertRaises(KeyError):
            gallery.install("catalog-extra",self.root)
        self.fetcher.assert_not_called()

    def test_assets_symlink_escape_is_rejected_before_creating_dirs(self):
        outside=self.root/"outside"
        outside.mkdir()
        (self.root/"assets").symlink_to(outside,target_is_directory=True)
        with self.assertRaises(ValueError):
            gallery.install(self.pkg,self.root)
        self.assertEqual(list(outside.iterdir()),[])
        self.assertFalse((outside/self.pkg).exists())
        self.fetcher.assert_not_called()


class ManifestCatalog(unittest.TestCase):
    ORIGINAL = {
        "maomao", "maomao v2", "miffy", "minimal-dark", "minimal-light",
        "pctrade--Cealetia-Replica", "pctrade--Gruvbox", "pctrade--Catppuccin",
        "pctrade--Outline", "samurai", "pctrade--Rails", "pctrade--Ryuko",
    }

    def test_full_manifest_pins_all_135_presets(self):
        self.assertEqual(len(gallery.CATALOG), 135)
        self.assertTrue(self.ORIGINAL.issubset(gallery.CATALOG))
        for key, source in gallery.CATALOG.items():
            self.assertTrue(gallery._valid_entry(key, source), key)
            self.assertIn(source["repo"], gallery.REPOS)
            self.assertRegex(source["revision"], r"^[a-f0-9]{40}$")
            configs = [rel for rel in source["files"] if rel.endswith(".json")]
            self.assertEqual(len(configs), 1, key)
            basenames = [rel.rsplit("/", 1)[-1] for rel in source["files"]]
            self.assertEqual(len(basenames), len(set(basenames)), key)
            for rel, (size, digest) in source["files"].items():
                self.assertTrue(gallery._safe_rel(rel), key)
                self.assertIn(rel.rsplit(".", 1)[-1].lower(), {"png", "webp", "jpg", "jpeg", "json"}, key)
                self.assertTrue(0 < size <= 32 * 1024 ** 2, key)
                self.assertRegex(digest, r"^[a-f0-9]{40}$")
        self.assertEqual({source["repo"] for source in gallery.CATALOG.values()}, gallery.REPOS)
        self.assertEqual(
            gallery.CATALOG["pctrade--Cealetia-Replica"]["adjustments"]["frameTone"], "paper"
        )
        self.assertEqual(gallery.CATALOG["pctrade--Gruvbox"]["adjustments"]["widgetAlpha"], 65)
        self.assertEqual(gallery.CATALOG["pctrade--Catppuccin"]["adjustments"]["barStyle"], "clear")

    def test_catalog_exposes_repo_and_downloaded_without_network(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(gallery, "urlopen") as fetch:
                items = gallery.catalog(Path(folder))
                fetch.assert_not_called()
        self.assertEqual(len(items), 135)
        self.assertEqual({item["repo"] for item in items}, gallery.REPOS)
        self.assertTrue(all(item["remote"] and item["downloaded"] is False for item in items))
        self.assertTrue(all(item["bytes"] > 0 for item in items))

    def test_explicit_refresh_uses_allowlisted_trees_and_valid_extensions(self):
        tree_a = {
            "sha": "a" * 40,
            "tree": [
                {"path": "presets/NewTheme/NewTheme.json", "type": "blob", "size": 12, "sha": "1" * 40},
                {"path": "presets/NewTheme/bg.png", "type": "blob", "size": 40, "sha": "2" * 40},
                {"path": "presets/NewTheme/evil.sh", "type": "blob", "size": 10, "sha": "3" * 40},
                {"path": "presets/Nested/nested/other.json", "type": "blob", "size": 5, "sha": "4" * 40},
                {"path": "presets/../escape/bg.png", "type": "blob", "size": 5, "sha": "5" * 40},
                {"path": "presets/NoJson/bg.png", "type": "blob", "size": 5, "sha": "6" * 40},
                {"path": "presets/Bad/bad.json", "type": "blob", "size": 5, "sha": "7" * 40},
                {"path": "presets/Bad/bad.json", "type": "blob", "size": 5, "sha": "8" * 40},
            ],
        }
        tree_b = {
            "sha": "b" * 40,
            "tree": [
                {"path": "presets/NewBlap/NewBlap.json", "type": "blob", "size": 9, "sha": "9" * 40},
                {"path": "presets/NewBlap/preview.webp", "type": "blob", "size": 30, "sha": "a" * 40},
                {"path": "outside/should-ignore.png", "type": "blob", "size": 3, "sha": "b" * 40},
            ],
        }

        def fake_urlopen(url, timeout):
            self.assertGreater(timeout, 0)
            self.assertTrue(url.startswith("https://api.github.com/repos/"))
            for repo, payload in (("pctrade/end4-pCpresets", tree_a), ("Blapples/wallpapers", tree_b)):
                if "/repos/" + repo + "/git/trees/" in url:
                    return BytesIO(json.dumps(payload).encode())
            raise AssertionError(url)

        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            with patch.object(gallery, "urlopen", side_effect=fake_urlopen) as fetch:
                found = gallery.refresh(cache)
                self.assertEqual(fetch.call_count, 2)
            self.assertEqual(set(found), {"pctrade--NewTheme", "NewBlap"})
            self.assertEqual(found["pctrade--NewTheme"]["repo"], "pctrade/end4-pCpresets")
            self.assertEqual(found["NewBlap"]["repo"], "Blapples/wallpapers")
            self.assertNotIn("presets/NewTheme/evil.sh", found["pctrade--NewTheme"]["files"])
            self.assertNotIn("pctrade--Nested", found)
            self.assertTrue(all(gallery._valid_entry(k, v) for k, v in found.items()))
            extra = cache / "catalog-extra.json"
            self.assertTrue(extra.is_file() and not extra.is_symlink())
            items = gallery.catalog(cache)
            self.assertEqual(len(items), 137)
            added = {item["id"]: item for item in items if item["id"] in found}
            self.assertEqual(set(added), set(found))
            self.assertTrue(all(item["repo"] in gallery.REPOS and item["downloaded"] is False
                                for item in added.values()))
            # Tampered cache entries are discarded instead of trusted.
            index = json.loads(extra.read_text(encoding="utf-8"))
            index["pctrade--NewTheme"]["repo"] = "attacker/repo"
            extra.write_text(json.dumps(index), encoding="utf-8")
            self.assertEqual(len(gallery.catalog(cache)), 136)

    def test_oversized_extra_index_is_rejected_and_existing_file_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            cache=Path(folder)
            extra=cache/"catalog-extra.json"
            extra.write_text("{}",encoding="utf-8")
            source={"repo":"Blapples/wallpapers","revision":"a"*40,"author":"Test",
                    "files":{"preset/config.json":blob(b"{}")}}
            entries={f"theme-{i}":source for i in range(5)}
            with patch.object(gallery,"MAX_EXTRA_BYTES",64):
                with self.assertRaises(ValueError):
                    gallery._write_extra(cache,entries)
            self.assertEqual(extra.read_text(encoding="utf-8"),"{}")
            with patch.object(gallery,"MAX_EXTRA_BYTES",64), \
                 patch.dict(gallery.CATALOG,{},clear=True), \
                 patch.object(gallery,"REPOS",{"Blapples/wallpapers"}):
                long_name="L"*80
                tree={"sha":"a"*40,"truncated":False,"tree":[
                    {"path":f"presets/{long_name}/{long_name}.json","type":"blob","size":12,"sha":"1"*40},
                    {"path":f"presets/{long_name}/{'B'*80}.png","type":"blob","size":40,"sha":"2"*40},
                ]}
                def fake_urlopen(url,timeout):
                    return BytesIO(json.dumps(tree).encode())
                with patch.object(gallery,"urlopen",side_effect=fake_urlopen):
                    with self.assertRaises(ValueError):
                        gallery.refresh(cache)
            self.assertEqual(extra.read_text(encoding="utf-8"),"{}")

    def test_truncated_tree_payload_is_rejected_without_publishing(self):
        payload={"sha":"a"*40,"truncated":True,"tree":[
            {"path":"presets/Theme/Theme.json","type":"blob","size":12,"sha":"1"*40},
        ]}
        def fake_urlopen(url,timeout):
            return BytesIO(json.dumps(payload).encode())
        with tempfile.TemporaryDirectory() as folder:
            cache=Path(folder)
            extra=cache/"catalog-extra.json"
            extra.write_text("{}",encoding="utf-8")
            with patch.object(gallery,"urlopen",side_effect=fake_urlopen) as fetch:
                with self.assertRaises(ValueError):
                    gallery.refresh(cache)
            fetch.assert_called_once()
            self.assertEqual(extra.read_text(encoding="utf-8"),"{}")

    def test_refresh_cli_is_opt_in_and_catalog_never_calls_it(self):
        from contextlib import redirect_stdout
        from io import StringIO
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(gallery, "urlopen") as fetch, \
                 patch.object(gallery, "refresh", return_value={"x": {}}) as refresh, \
                 patch.object(gallery, "catalog", return_value=[]):
                gallery.catalog(Path(folder))
                fetch.assert_not_called()
                refresh.assert_not_called()
                output = StringIO()
                with redirect_stdout(output):
                    code = gallery.main(["--refresh"])
                self.assertEqual(code, 0)
                refresh.assert_called_once_with()
                self.assertEqual(json.loads(output.getvalue())["refreshed"], 1)


class DesktopImages(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.art=b"local wallpaper"
        self.key=("sample.png",len(self.art),hashlib.sha256(self.art).hexdigest(),"https://example.invalid/art")
        manifest=patch.dict(desktop.ASSETS,{"windows":self.key,"ubuntu":self.key},clear=True)
        manifest.start()
        self.addCleanup(manifest.stop)

    def test_missing_previews_never_occupy_a_wallpaper_slot(self):
        picture = self.root / "foto válida.JPEG"
        picture.write_bytes(self.art)
        blank = self.root / "vazia.png"
        blank.touch()
        folder = self.root / "pasta.jpg"
        folder.mkdir()
        names = [picture, self.root/"ausente.png", folder, blank, picture, "relativa.jpg", "https://example.invalid/test.png"]
        with patch.object(desktop, "urlopen") as fetch:
            self.assertEqual(desktop.existing_images([str(path) for path in names]), [str(picture)])
            fetch.assert_not_called()

    def test_no_network_for_list_and_valid_cache(self):
        bundled = str((LAB / "paisagem" / "metro-revamped.webp").resolve())
        with patch.object(desktop,"urlopen",return_value=BytesIO(self.art)) as fetch:
            self.assertEqual(desktop.catalog(self.root),{"windows81":bundled})
            fetch.assert_not_called()
            desktop.install("windows81",self.root)
            fetch.assert_not_called()
            desktop.install("windows",self.root)
            desktop.install("windows",self.root)
            fetch.assert_called_once()
            saved=desktop.catalog(self.root)
            self.assertEqual(Path(saved["windows"]).read_bytes(),self.art)
            self.assertEqual(saved["windows81"],bundled)

    def test_mismatch_does_not_overwrite_existing_file(self):
        (self.root/self.key[0]).write_bytes(b"before")
        with patch.object(desktop,"urlopen",return_value=BytesIO(self.art+b"tail")),self.assertRaises(ValueError):
            desktop.install("windows",self.root)
        self.assertEqual((self.root/self.key[0]).read_bytes(),b"before")
        self.assertNotIn("windows",desktop.catalog(self.root))

    def test_extract_only_the_configured_image(self):
        package=b"pinned package"
        with patch.object(desktop,"NOBLE",(len(package),hashlib.sha256(package).hexdigest())), \
             patch.object(desktop,"urlopen",return_value=BytesIO(package)), \
             patch.object(desktop.subprocess,"run",side_effect=[subprocess.CompletedProcess([],0,b"archive"),
                                                          subprocess.CompletedProcess([],0,self.art)]) as unpack:
            desktop.install("ubuntu",self.root)
            self.assertEqual(unpack.call_args_list[0].args[0][-1],"data.tar.zst")
            self.assertEqual(unpack.call_args_list[1].args[0][-1],"./usr/share/backgrounds/warty-final-ubuntu.png")
            self.assertEqual((self.root/"sample.png").read_bytes(),self.art)

    def test_package_hash_checked_before_unpacking(self):
        with patch.object(desktop,"urlopen",return_value=BytesIO(b"bad package")), \
             patch.object(desktop.subprocess,"run") as unpack,self.assertRaises(ValueError):
            desktop.install("ubuntu",self.root)
        unpack.assert_not_called()
        self.assertFalse((self.root/self.key[0]).exists())

    def test_bundled_asset_rejects_symlinked_file_and_symlinked_dir(self):
        outside = self.root / "outside"
        outside.mkdir()
        target = outside / "metro-revamped.webp"
        target.write_bytes(self.art)

        # Case 1: symlinked file inside regular paisagem directory.
        install_a = self.root / "install-a" / "paisagem"
        install_a.mkdir(parents=True)
        linked_file = install_a / "metro-revamped.webp"
        linked_file.symlink_to(target)
        valid_file = install_a / "valid.webp"
        valid_file.write_bytes(self.art)
        outside_sub = outside / "sub"
        outside_sub.mkdir()
        (outside / "valid.webp").write_bytes(b"escaped")
        sub_link = install_a / "sub"
        sub_link.symlink_to(outside_sub, target_is_directory=True)
        with patch.object(desktop, "BUNDLED_DIR", install_a), \
             patch.dict(desktop.BUNDLED_ASSETS, {"windows81": linked_file}, clear=True):
            self.assertNotIn("windows81", desktop.catalog(self.root))
            self.assertEqual(desktop.existing_images([str(linked_file)]), [])
            self.assertEqual(desktop.existing_images([f"/{linked_file}"]), [])
            self.assertEqual(desktop.existing_images([str(sub_link / ".." / "valid.webp")]), [])
            self.assertEqual(desktop.existing_images([f"/{sub_link}/../valid.webp"]), [])
            self.assertEqual(desktop.existing_images([str(install_a / ".." / "paisagem" / "valid.webp")]), [])
            self.assertEqual(desktop.existing_images([f"{install_a}//./valid.webp"]), [str(valid_file.resolve())])
            self.assertEqual(desktop.existing_images([f"/{valid_file}"]), [str(valid_file.resolve())])
            self.assertEqual(desktop.existing_images([str(target)]), [str(target)])

        # Case 2: symlinked paisagem directory pointing outside the installation.
        install_b = self.root / "install-b"
        install_b.mkdir()
        linked_dir = install_b / "paisagem"
        linked_dir.symlink_to(outside, target_is_directory=True)
        with patch.object(desktop, "BUNDLED_DIR", linked_dir), \
             patch.dict(desktop.BUNDLED_ASSETS, {"windows81": linked_dir / "metro-revamped.webp"}, clear=True):
            self.assertNotIn("windows81", desktop.catalog(self.root))
            self.assertEqual(desktop.existing_images([str(linked_dir / "metro-revamped.webp")]), [])
            self.assertEqual(desktop.existing_images([f"/{linked_dir}/metro-revamped.webp"]), [])
            self.assertEqual(desktop.existing_images([str(target)]), [str(target)])

        profile_text = (LAB / "DesktopProfile.qml").read_text(encoding="utf-8")
        suggestions_lines = [line for line in profile_text.splitlines() if "readonly property var suggestions:" in line]
        self.assertEqual(len(suggestions_lines), 1)
        self.assertNotIn("host.metroRevampedPath", suggestions_lines[0])
        self.assertIn("readonly property var collection: rawCollection.filter(path => !isBundledPath(path) || isSafeBundled(path))", profile_text)
        self.assertIn(".filter(path => path && (!isBundledPath(path) || isSafeBundled(path)))", profile_text)
        self.assertIn("if (host.activePath && (!isBundledPath(host.activePath) || isSafeBundled(host.activePath)) && !paths.includes(host.activePath))", profile_text)
        self.assertIn("if (isBundledPath(p.wallpaper)) {", profile_text)
        self.assertIn("pendingWallpaper = p.wallpaper.replace(/\\/+/g, \"/\")", profile_text)
        self.assertIn("rawCollection.filter(isBundledPath)", profile_text)
        self.assertIn("if (pendingWallpaper) candidates.push(pendingWallpaper)", profile_text)
        self.assertIn("const validated = isSafeBundled(candidate) ? candidate : \"\"", profile_text)
        self.assertIn("const backdrop = rawBackdrop && rawBackdrop.wallpaper && isBundledPath(rawBackdrop.wallpaper) && !isSafeBundled(rawBackdrop.wallpaper)", profile_text)
        self.assertIn("if (prefs.pendingLook !== lookTarget) return", profile_text)
        self.assertIn("if (error || !localOk) {", profile_text)


if __name__=="__main__":
    unittest.main()
