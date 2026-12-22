"""Render the native preferences in a private software-only Quickshell."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from portable_fixture import private_env, stage_private_binaries

LAB = Path(__file__).resolve().parents[1]


def stage(root):
    app = root / "controls"
    app.mkdir(mode=0o700)
    for pattern in ("*.qml", "*.js", "icons/*.svg", "icons/ananta.png", "tuning.json", "adapters/*/*.qml", "adapters/*/*.js",
                    "ananta_state.py", "binaries.py", "local_video.py", "wallpaper_video.py", "launcher_files.py", "desktop_launch.py", "share_code.py", "palette_export.py", "calendar_events.py", "shell_profile.py", "screenshot.py", "capture_ink.py", "fontes/*.woff2", "vendor/tomlkit/**/*.py"):
        for source in LAB.glob(pattern):
            if source.name == "shell.qml":
                continue
            dest = app / source.relative_to(LAB)
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
    stage_private_binaries(app, ("qrencode", "ffmpeg"))
    # The fixture has no live gallery, home pictures, IPC, or network.
    for name, sample in (("gallery", {"ok":True, "items":[]}), ("end4_presets", []),
                         ("desktop_assets", {"ok": True, "files": {}, "local": []})):
        (app / (name + ".py")).write_text("print(" + repr(json.dumps(sample)) + ")\n")
    # Synthetic protocol peer only. The production helper is never staged.
    (app / "keyboard_state.py").write_text("""import json,os,sys
assert sys.argv[1:]==['serve'] and os.environ['MAFU_NESTED']
layout='us'
for line in sys.stdin:
    assert line in ['read\\n','next\\n']
    if line=='next\\n': layout='br' if layout=='us' else 'us'
    print(json.dumps(dict(ok=True,backend="hyprland",layout=layout,caps=False,
                          num=True,scroll=None,canSwitch=True,name=str(os.getpid()))),flush=True)
""")
    # Only the fixture copy accepts the virtual output. Never copy the real
    # brightness helper or expose any devices to this offscreen process.
    device = (app / "DisplayDevice.qml").read_text()
    gate = "(jayHardware || dailyHardware) && validOutput"
    assert device.count(gate) == 1 and not (app / "display_light.py").exists()
    (app / "FixtureDevice.qml").write_text(device.replace(gate, 'name === "VO-1"'))
    (app / "display_light.py").write_text("""import json, os, sys
assert os.environ["MAFU_NESTED"] and sys.argv[2] == "VO-1"
cmd = " ".join([sys.argv[1], *sys.argv[3:]])
with open(os.path.join(os.environ["HOME"], "light-calls"), "a") as calls:
    print(cmd, file=calls)
if cmd == "set 73":
    import time
    time.sleep(0.22)
value = {"read": 40, "set 51": -1, "set 62": 62, "set 73": 73, "set 32": 32,
         "step 5": 37, "step 10": 47}.get(cmd,-2)
print(json.dumps(dict(ok=value>=0, value=value, backend="ddc",
                      reason=cmd if value==-2 else "unconfirmed" if value<0 else "")), flush=True)
sys.exit(int(value<0))
""")
    # Synthetic gamma helper: accepts only the exact protocol the QML sends and
    # records the lines. No Wayland connection or physical LUT is involved.
    gamma = root / "ananta-gamma-fixture"
    gamma.write_text("""#!/usr/bin/python3
import json, os, sys
assert sys.argv[1:] == ["--output", "VO-1"], sys.argv
log = os.path.join(os.environ["HOME"], "gamma-calls")
print(json.dumps({"event": "ready", "size": 8}), flush=True)
for raw in sys.stdin:
    line = raw.rstrip("\\n")
    with open(log, "a") as calls:
        print(line, file=calls, flush=True)
    parts = line.split()
    try:
        ok = (len(parts) == 4 and parts[0] == "GAMMA" and
              0.5 <= float(parts[1]) <= 2.0 and 2000 <= int(parts[2]) <= 6500 and
              10 <= int(parts[3]) <= 100)
    except ValueError:
        ok = False
    if not ok:
        print(json.dumps({"event": "failed", "reason": "input"}), flush=True)
        sys.exit(1)
    print(json.dumps({"event": "applied"}), flush=True)
""")
    gamma.chmod(0o500)
    for test in ("ScreenProbe.qml","screen_frame.py","CalendarProbe.qml","WindowProbe.js"):
        shutil.copyfile(LAB/"tests"/test,app/test)
    (app / "events.ics").write_text(
        "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nUID:ananta-test-weekly\n"
        "SUMMARY:Ensaio de piano\nDTSTART:20261213T083000\nDTEND:20261213T100000\n"
        "RRULE:FREQ=WEEKLY;COUNT=3\nEND:VEVENT\nBEGIN:VEVENT\nUID:ananta-test-trip\n"
        "SUMMARY:Viagem a João Pessoa\nDTSTART;VALUE=DATE:20261212\n"
        "DTEND;VALUE=DATE:20261214\nEND:VEVENT\nEND:VCALENDAR\n")
    (app / "paisagem").mkdir()
    shutil.copyfile(LAB/"paisagem/entardecer.webp",app/"paisagem/entardecer.webp")
    shutil.copyfile(LAB/"color-preview.frag.qsb",app/"color-preview.frag.qsb")
    return app


def stage_icons(app):
    # Only synthetic icon trees. Call the production parser and resolver with
    # these explicit roots, never the personal/system catalog or a live bus.
    shutil.copyfile(LAB/"tests"/"icon_fixture.py", app/"icon_themes.py")
    shutil.copyfile(LAB/"icon_themes.py", app/"catalog_impl.py")
    for module in ("power_actions.py","session_identity.py"):
        shutil.copyfile(LAB/module, app/module)
    for theme,label,tint in (("Violet","Violeta","#8c65e1"),("Ocean","Oceano","#008ea0"),
                             ("Slow","Slow","#d20000"),("Empty","Sem correspondências","#555555")):
        dest=app/"synthetic-icons"/theme
        folder=dest/"48x48/apps"
        folder.mkdir(mode=0o700,parents=True)
        (dest/"index.theme").write_text(
            f"[Icon Theme]\nName={label}\nDirectories=48x48/apps\n\n"
            "[48x48/apps]\nSize=48\nType=Fixed\nContext=Applications\n")
        shapes={"atlas":"M12 34L24 11L36 34H30L24 22L18 34Z",
                "cafe":"M11 16H31V19H38V29H31V34H16L11 29ZM31 22V26H35V22Z",
                "nova":"M24 6L29 19L42 24L29 29L24 42L19 29L6 24L19 19Z",
                "extra-129":"M10 14L17 24L10 34H15L22 24L15 14ZM24 30H36V34H24Z"}
        if theme=="Empty": shapes={"other":shapes["atlas"]}
        for name,path in shapes.items():
            (folder/(name+".svg")).write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'
                f'<rect width="48" height="48" rx="13" fill="{tint}"/><path d="{path}" fill="white"/></svg>')


def check_qr_encoder(app, env):
    """Exercise the real encoder here, keeping the unit tests portable."""
    def encode(text):
        result = subprocess.run(
            ["/usr/bin/python3", "-ISB", str(app / "share_code.py")],
            cwd=app, env=env, input=json.dumps(text).encode(), capture_output=True,
            timeout=5, check=True,
        )
        code = json.loads(result.stdout)
        assert code.get("ok") and code["image"].startswith("iVBORw0KGgo"), code.get("reason")
        return code["image"]

    assert encode("Bom dia!\n📎") == encode("Bom dia!\n📎")
    assert encode("a" * 1536) != encode("a" * 1535 + "b")
    print("[ok] qrencode com Unicode e duas entradas de 1536 bytes", flush=True)


def run():
    if (os.getuid() == 0 or os.getenv("ANANTA_HYPRLAND_OFFSCREEN") != "1" or
            any(Path(p).exists() for p in ("/dev/dri", "/dev/input", "/dev/kfd", "/dev/fb0"))):
        raise RuntimeError("Require offscreen systemd service with PrivateDevices=yes")
    dest = None
    if os.getenv("ANANTA_UI_SHOTS"):
        dest = Path(os.environ["ANANTA_UI_SHOTS"])
        if (dest.resolve() != dest or not dest.is_absolute() or dest.is_relative_to("/tmp")
                or dest.parent.stat().st_uid != os.getuid()):
            raise RuntimeError("Require an unused output folder outside private /tmp")
        dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="validar-jay-", dir="/tmp") as name:
        root = Path(name)
        env = private_env(root)
        env.update(QT_QUICK_CONTROLS_STYLE="Basic", ANANTA_UI_TEST="1",
                   MALLOC_ARENA_MAX="2", MALLOC_TRIM_THRESHOLD_="131072",
                   XDG_DATA_DIRS=str(root / "data"), ANANTA_SHOTS=str(root) if dest else "",
                   ANANTA_GAMMA_HELPER=str(root / "ananta-gamma-fixture"))
        folder = Path(env["HOME"]) / "Documentos"
        folder.mkdir(mode=0o700)
        (folder/"Café com maçã #1.txt").write_text("Private fixture — a contents match must never occur")
        (folder/"Café com maçã #1.desktop").touch()
        (folder/"Café link").symlink_to(folder/"Café com maçã #1.txt")
        (folder/"Café pasta").mkdir(mode=0o700)
        app = stage(root)
        # A fresh Qt engine per skin avoids keeping every font atlas and every
        # screenshot alive while exercising all fields in the 224 MiB lab.
        short = os.environ.get("ANANTA_DESKTOP_TEST") == "1"
        probes = [("DesktopProbe", 0)]
        if short:
            # Keep five font atlases out of the smaller desktop-only unit while
            # each operation waits for its own real Python writer.
            env["ANANTA_DESKTOP_TEST"]="1"
            # The last process runs the window targets, power, frame and
            # keyboard tests without keeping a loaded note editor in memory.
            probes=[("DesktopProbe",i) for i in range(6)]
        elif os.environ.get("ANANTA_ICONS_TEST")=="1":
            stage_icons(app)
            probes = [("IconProbe",i) for i in range(5)]
        elif os.environ.get("ANANTA_UPDATES_TEST")=="1":
            # Never stage the real helper in this fixture.
            assert not (app/"updates.py").exists()
            shutil.copyfile(LAB/"tests"/"update_fixture.py", app/"updates.py")
            assert not (app / "shell_update.py").exists()
            shutil.copyfile(LAB / "tests" / "shell_update_fixture.py", app / "shell_update.py")
            probes = [("ShellUpdateProbe", 0), ("UpdatesProbe", 0)]
        elif os.environ.get("ANANTA_RECOVERY_TEST") == "1":
            # Never stage the real installer in this fixture.
            assert not (app / "user_install.py").exists()
            shutil.copyfile(LAB / "tests" / "recovery_fixture.py", app / "user_install.py")
            probes = [("RecoveryProbe", 0)]
        elif os.environ.get("ANANTA_CLIP_TEST")=="1":
            for name in ("clip_session.py","convert_image.py"):
                shutil.copyfile(LAB / name, app / name)
            shutil.copyfile(LAB/"clipboard.py", app/"clip_worker.py")
            shutil.copyfile(LAB/"tests/clip_fixture.py", app/"clipboard.py")
            profile = root/"state/ananta/editor/shell.json"
            profile.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            profile.write_text(json.dumps({"version":1,"reduceMotion":True,"deviceOptions":{"clipHyprland":True}}))
            env.update(ANANTA_CLIP_IMAGES="1",ANANTA_TEST_PARENT=str(os.getpid()))
            probes=[("ClipProbe",i) for i in range(12)]
        elif os.environ.get("ANANTA_SEARCH_TEST") == "1":
            probes = [("SurfaceProbe", 1), ("SurfaceProbe", 5)]
        elif os.environ.get("ANANTA_LAUNCHER_TEST") == "1":
            env["ANANTA_LAUNCHER_TEST"] = "1"
            probes = [("EditorProbe", i) for i in (4, 0, 1, 2, 3)]
        elif os.environ.get("ANANTA_WRITES_TEST") == "1":
            probes = [("WriteProbe", i) for i in range(5)]
        elif os.environ.get("ANANTA_WALLPAPER_TEST") == "1":
            probes = [("WallpaperProbe", 0)] + [("PresetProbe", i) for i in range(7)]
        elif os.environ.get("ANANTA_WIDGET_TEST")=="1":
            probes = [("SurfaceProbe", 4), ("StatsRecoveryProbe", 0)]
        elif not short:
            check_qr_encoder(app, env)
            probes.extend([("LightProbe", 0), ("TypeProbe", 0),
                           *(("EditorProbe", i) for i in range(5)),
                           *(("TuningProbe", i) for i in range(5)), ("SurfaceProbe", 0), ("SurfaceProbe", 2),
                           ("SurfaceProbe", 3), ("SurfaceProbe", 1), ("SurfaceProbe", 5), ("SurfaceProbe", 4),
                           ("SurfaceProbe", 6)])
        for probe, index in probes:
            # The previous probe already exited and its stdout was checked.
            # Discard its private Quickshell logs before starting another engine.
            shutil.rmtree(root/'runtime/quickshell',ignore_errors=True)
            cache_dir = Path(env["XDG_CACHE_HOME"])
            shutil.rmtree(cache_dir, ignore_errors=True)
            cache_dir.mkdir(mode=0o700, exist_ok=True)
            env["ANANTA_PROBE_INDEX"] = str(index)
            env["XDG_DATA_DIRS"] = env["XDG_DATA_HOME"]
            if probe=='StatsRecoveryProbe':
                (app/'system_stats.py').write_text('''import pathlib, time
count = pathlib.Path(__file__).with_name('attempts')
n = int(count.read_text())+1 if count.exists() else 1
count.write_text(str(n))
if n<=4:
    raise SystemExit(1)
print('{"cpu":23}',flush=True)
time.sleep(20)
''')
            if probe == "SurfaceProbe" and index == 5:
                # Give all launcher layouts the same long list, without
                # discovering or executing any applications on the host.
                apps = root / "catalog" / "applications"
                apps.mkdir(parents=True)
                for number in range(180):
                    (apps / f"fixture-{number:03}.desktop").write_text(
                        f"[Desktop Entry]\nType=Application\nName=Fixture {number:03}\nExec=/usr/bin/false\n")
                env["XDG_DATA_DIRS"] = str(apps.parent)
            if probe=="SurfaceProbe" and index==4 and Path("/usr/bin/ffmpeg").is_file():
                movie=Path(env["HOME"])/"Vídeo de teste #1.webm"
                subprocess.run(["/usr/bin/ffmpeg","-v","error","-filter_threads","1","-f","lavfi",
                                "-i","testsrc2=size=192x108:rate=8","-t","2","-an","-c:v","libvpx",
                                "-threads","1","-deadline","realtime",str(movie)],cwd=root,env=env,
                               stdin=subprocess.DEVNULL,timeout=6,check=True)
                env["ANANTA_TEST_VIDEO"]=str(movie)
            elif probe=="WallpaperProbe" and Path("/usr/bin/ffmpeg").is_file():
                movie=Path(env["HOME"])/"Vídeo de teste #1.mp4"
                subprocess.run(["/usr/bin/ffmpeg","-v","error","-filter_threads","1","-f","lavfi",
                                "-i","testsrc2=size=640x360:rate=60","-t","1","-an","-c:v","libx264",
                                "-preset","ultrafast","-pix_fmt","yuv420p","-threads","1",str(movie)],
                               cwd=root,env=env,stdin=subprocess.DEVNULL,timeout=10,check=True)
                env["ANANTA_TEST_VIDEO"]=str(movie)
            else:
                env.pop("ANANTA_TEST_VIDEO",None)
            code = (LAB / "tests" / (probe + ".qml")).read_text()
            if probe == "PresetProbe":
                profile = root / "state/ananta/editor/shell.json"
                profile.unlink(missing_ok=True)
                for marker in app.glob("ready-*"):
                    marker.unlink()
                for name in ("desktop_assets.py", "gallery.py"):
                    shutil.copyfile(LAB / "tests/presets_fixture.py", app / name)
                for name in ("Red", "Blue", "Green", "Personal"):
                    color = "white" if name == "Personal" else name
                    (app / (name + " #1.svg")).write_text(
                        '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180">'
                        f'<rect width="320" height="180" fill="{color}"/></svg>')
            if probe == "WriteProbe":
                profile = root / "state/ananta/editor/shell.json"
                profile.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                profile.write_text(json.dumps({"version":1,"notes":["Original","B"],"reduceMotion":True,
                                               "deviceOptions":{"noteAutosave":False}}))
            if probe == "ClipProbe":
                saved = json.loads(profile.read_text())
                options = saved.setdefault("deviceOptions", {})
                if index == 7:
                    options["clipAutoStart"] = "off"
                elif index in (6, 8, 10, 11):
                    options["clipAutoStart"] = "text"
                profile.write_text(json.dumps(saved))
                if index == 11:
                    (root / "runtime/fail-clear").write_text("1")
            if probe in ("IconProbe","ClipProbe"):
                # Reuse the tuning harness's synthetic palette/profile and recursive lookup.
                reference=(LAB/"tests"/"TuningProbe.qml").read_text()
                code=code.replace("// TUNING_PROFILE",reference[
                    reference.index("    readonly property var profile:"):reference.index("    Window {")
                ].replace('    function fileUrl(path:string):string {return path ? "file://"+path : ""}',""))
                code=code.replace("// FIND_AND_FAIL",reference[
                    reference.index("    function find("):reference.index("    function shot(")])
            if probe=="IconProbe":
                shell=(LAB/"shell.qml").read_text()
                for token,start,end in (
                    ("// ICON_ROUTING","    function appIconUrl(","    readonly property var appIcons:"),
                    ("// FILE_URL","    function fileUrl(","    function localPath("),
                ):
                    assert code.count(token)==shell.count(start)==shell.count(end)==1
                    code=code.replace(token,shell[shell.index(start):shell.index(end,shell.index(start))])
            if probe=="UpdatesProbe":
                # DesktopTools depends on a real PanelWindow backend. Run its
                # actual dispatch functions without loading any Wayland surface.
                for token, filename, start, end in (
                    ("// BAR_OPEN", "DesktopBar.qml", "    function open(key:", "    function openNativeMenu("),
                    ("// CONTROLS_DISPATCH", "DesktopTools.qml", "    function fromScreen(", "    Process {\n        id: koral"),
                ):
                    text=(LAB/filename).read_text()
                    assert code.count(token)==text.count(start)==text.count(end)==1
                    code=code.replace(token, text[text.index(start):text.index(end,text.index(start))])
            if "__MODULES__" in code:
                shell = (LAB / "shell.qml").read_text()
                catalog = shell[shell.index("readonly property var modules:"):shell.index("    function info(")]
                code = code.replace("__MODULES__", catalog.replace("root.", "test."))
            (app / "shell.qml").write_text(code)
            try:
                result = subprocess.run(["/usr/bin/qs", "-n", "-p", str(app)], env=env, cwd=root, timeout=34,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            except subprocess.TimeoutExpired as exc:
                if dest:
                    for p in root.glob("*.png"):
                        if not p.is_symlink() and p.stat().st_size < 5*1024**2:
                            shutil.copyfile(p, dest / p.name)
                raise RuntimeError((exc.output or b"").decode(errors="replace")[-3000:]) from exc
            log = result.stdout.decode(errors="replace")
            if probe=='StatsRecoveryProbe' and 'PANELS_OK' in log:
                assert (app/'attempts').read_text()=='5'
            if probe == "ClipProbe" and "PANELS_OK" in log:
                mode=json.loads(profile.read_text()).get("deviceOptions",{}).get("clipAutoStart","off")
                assert mode==["images","images","text","text","off","off","text","text","text","text","text","text"][index],mode
                assert "second line" not in profile.read_text() and "base64" not in profile.read_text()
                if index==1:
                    assert (root/"runtime/copied-original").exists()
                if index in (4,5):
                    assert not (root/"runtime/clipboard.sock").exists()
                if index==11:
                    attempts=(root/"runtime/clear-attempts").read_text().splitlines()
                    assert attempts[-2:]==["failed","ok"] and attempts.count("failed")==1,attempts
            if probe == "PresetProbe" and "PANELS_OK" in log:
                saved = json.loads(profile.read_text())
                if index == 5:
                    assert saved["barStyle"] == "islands" and saved["barScreenGap"] == 0
                    assert saved["barGapBeforeConcave"] == -1 and not saved["includeBackdrop"]
                elif index == 6:
                    assert saved["lookId"] == "system:macos" and saved["wallpaper"] == str(app / "Green #1.svg")
                    assert saved["avatarPath"] == str(app / "Green #1.svg") and not saved["portraitPath"]
                    assert saved["presetPhotos"] == {"avatar": "", "portrait": ""}
                else:
                    assert saved["lookId"] == ("web:two" if index in (0, 3, 4) else "system:windows")
                    assert saved["wallpaper"] == str(app / "Blue #1.svg")
                if index == 4:
                    assert (app / "ready-failed").exists()
                if index in (0, 3, 4):
                    assert saved["avatarPath"] == str(app / "Green #1.svg")
                    assert saved["portraitPath"] == str(app / "Red #1.svg")
            if probe == "WriteProbe" and "PANELS_OK" in log:
                saved = json.loads(profile.read_text())
                if index==0:
                    assert saved["notes"]==["Cópia","Edição externa","B"], "unconfirmed note content"
                else:
                    assert saved.get("lockBlur")==60+index and saved.get("lockShade")==50+index, "lost lock controls"
            if probe == "LightProbe" and "PANELS_OK" in log:
                commands = (Path(env["HOME"]) / "light-calls").read_text().splitlines()
                assert commands == ["read", "set 51", "set 62", "set 73", "set 32", "step 5", "step 10", "set 73"], commands
                gamma_commands = (Path(env["HOME"]) / "gamma-calls").read_text().splitlines()
                assert gamma_commands == ["GAMMA 1.20 3800 80", "GAMMA 1.10 3200 70", "GAMMA 1.10 6500 100"], gamma_commands
            if dest:
                for p in root.glob("*.png"):
                    if not p.is_symlink() and p.stat().st_size < 5*1024**2:
                        if probe=="IconProbe":
                            with p.open("rb") as raw:
                                header=raw.read(24)
                            assert header[:8]==b"\x89PNG\r\n\x1a\n" and header[12:16]==b"IHDR"
                            assert int.from_bytes(header[16:20],"big")==1920 and int.from_bytes(header[20:24],"big")==1080
                        shutil.copyfile(p, dest / p.name)
                        p.unlink()
            if result.returncode or "PANELS_OK" not in log or any(p in log for p in
                    ("TypeError", "ReferenceError", "Unable to assign", "Cannot assign", "is not a type",
                     "Binding loop","attempted to evaluate a function in an invalid context", "PANELS_FAIL", "Failed to load configuration", "is not a function",
                     "Cannot override", "is not defined", "SyntaxError", "QML Connections:")):
                raise RuntimeError(f"{probe} exit {result.returncode}\n"+log[:2400] + "\n…\n" + log[-2400:])
            if probes[0][0]=="DesktopProbe" and (not short or index==5):
                current=json.loads((root/"state/ananta/editor/shell.json").read_text())
                assert current.get("deviceOptions",{}).get("frameOutputs")=="VO-Other", (probe, index)
            print("[ok]", probe, *[line.partition("PANELS_OK")[2] for line in log.splitlines() if "PANELS_OK" in line], flush=True)
        if os.environ.get("ANANTA_ICONS_TEST")=="1":
            log=(app/"icon-requests").read_text().splitlines()
            assert log.count("list")==len(probes),log
            for theme in ("Violet","Ocean"):
                assert log.count(theme+":128")>=len(probes) and log.count(theme+":6")>=len(probes),log
            state=json.loads((root/"state/ananta/editor/shell.json").read_text())
            assert not state.get("deviceOptions",{}).get("appIconTheme")
            assert "appIconTheme" not in state.get("tuning",{})
            return
        if os.environ.get("ANANTA_UPDATES_TEST")=="1":
            assert len((app / "shell-update-requests").read_text().splitlines()) == 18
            assert (app/"count").read_text()=="44"  # four per panel, one late worker, three edge cases
            return
        if os.environ.get("ANANTA_RECOVERY_TEST") == "1":
            requests = (app / "recovery-requests").read_text().splitlines()
            expected = [
                '["recuperar", "--json"]',
                '["recuperar", "--json", "--aplicar", "rollback"]',
                '["recuperar", "--json"]',
                '["recuperar", "--json"]',
                '["recuperar", "--json"]',
                '["recuperar", "--json", "--aplicar", "profile"]',
                '["recuperar", "--json"]',
                '["recuperar", "--json", "--aplicar", "repair"]',
                '["recuperar", "--json"]',
            ]
            assert requests == expected, requests
            assert (folder / "Café com maçã #1.txt").read_text() == "Private fixture — a contents match must never occur"
            return
        if short or any(os.environ.get(f"ANANTA_{mode}_TEST")=="1"
                        for mode in ("WIDGET","LAUNCHER","WRITES","WALLPAPER","CLIP")):
            return
        state = json.loads((root / "state/ananta/editor/shell.json").read_text())
        assert state["deviceOptions"].get("searchFolder1")==str(folder)
        assert "searchFolder1" not in state.get("tuning", {})
        if os.environ.get("ANANTA_SEARCH_TEST")=="1":
            assert state["deviceOptions"]=={"searchFolder1":str(folder)}
            return
        assert state["tuning"]["clockSeconds"] is True
        assert state["tuning"]["controlTiles"][:2] == ["bluetooth", "wifi"]
        expected = {"trayEnabled": True, "frameOutputs":"VO-Other", "clockAlarms":["07:25:0:1111111"], "searchFolder1":str(folder)}
        assert state["deviceOptions"] == expected, state["deviceOptions"]


if __name__ == "__main__":
    run()
