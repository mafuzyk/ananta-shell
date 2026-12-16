"""Local wallpaper video preparation: real ffmpeg on synthetic clips only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import local_video
import wallpaper_video

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


def make_clip(folder: Path, name: str, width: int, height: int, rate: int, seconds: float) -> Path:
    target = folder / name
    result = subprocess.run(
        [FFMPEG, "-v", "error", "-filter_threads", "1", "-f", "lavfi",
         "-i", f"testsrc2=size={width}x{height}:rate={rate}", "-t", str(seconds),
         "-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-threads", "1", str(target)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=25)
    if result.returncode:
        raise unittest.SkipTest("ffmpeg fixture encode failed: " + result.stderr[-200:])
    return target


def probe(path: Path) -> dict:
    result = subprocess.run(
        [FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15, check=True)
    return json.loads(result.stdout)


@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg e ffprobe são necessários")
class WallpaperVideo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        encoders = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True,
                                  text=True, timeout=15).stdout
        if "libx264" not in encoders:
            raise unittest.SkipTest("ffmpeg sem libx264")
        cls.tmp = tempfile.TemporaryDirectory(prefix="ananta-wallpaper-video-")
        cls.root = Path(cls.tmp.name)
        cls.home = cls.root / "home"
        cls.home.mkdir(mode=0o700)
        cls.env = dict(os.environ, HOME=str(cls.home), XDG_CACHE_HOME=str(cls.home / ".cache"))
        cls.clip = make_clip(cls.root, "Fonte #1.mp4", 1920, 1080, 60, 0.5)
        cls.small = make_clip(cls.root, "pequeno.mp4", 320, 180, 24, 0.5)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cli(self, *args, env=None):
        result = subprocess.run(
            [sys.executable, "-ISB", str(LAB / "wallpaper_video.py"), *args],
            env=env or self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 1, result.stdout + result.stderr)
        return result.returncode, json.loads(lines[0])

    def test_rejeita_origem_e_qualidade_invalidas(self):
        bad = [
            ("relative.mp4", "low"),
            (str(self.root / "nao-existe.mp4"), "low"),
            (str(self.clip), "ultra"),
        ]
        for source, quality in bad:
            code, data = self.run_cli("prepare", source, quality)
            self.assertEqual(code, 1)
            self.assertFalse(data["ok"])
        link = self.root / "atalho.mp4"
        if not link.exists():
            link.symlink_to(self.clip)
        code, data = self.run_cli("prepare", str(link), "low")
        self.assertEqual(code, 1)
        self.assertFalse(data["ok"])
        text = self.root / "texto.mp4"
        text.write_text("não é vídeo")
        code, data = self.run_cli("prepare", str(text), "low")
        self.assertEqual(code, 1)
        self.assertEqual(data["error"], "source")

    def test_qualidades_limitam_resolucao_fps_e_sao_reaproveitadas(self):
        expected = {
            "low": (960, 540, 24),
            "balanced": (1280, 720, 30),
            "high": (1920, 1080, 30),
        }
        paths = {}
        for quality, (width, height, rate) in expected.items():
            code, data = self.run_cli("prepare", str(self.clip), quality)
            self.assertEqual(code, 0, data)
            self.assertTrue(data["ok"])
            self.assertFalse(data["cached"])
            path = Path(data["path"])
            paths[quality] = path
            self.assertTrue(path.is_file())
            self.assertTrue(path.is_relative_to(self.home / ".cache" / "ananta" / "wallpapers"))
            self.assertTrue(local_video.allowed(str(path)))
            info = probe(path)
            video = [s for s in info["streams"] if s["codec_type"] == "video"]
            audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
            self.assertEqual(len(video), 1)
            self.assertEqual(audio, [])
            self.assertEqual(video[0]["codec_name"], "h264")
            self.assertEqual(video[0]["color_space"], "bt709")
            self.assertEqual((int(video[0]["width"]), int(video[0]["height"])), (width, height))
            self.assertEqual(video[0]["r_frame_rate"], f"{rate}/1")
            self.assertTrue(os.access(path.parent, os.F_OK))
            self.assertEqual(path.parent.stat().st_mode & 0o077, 0)
        self.assertEqual(len(set(paths.values())), 3)
        code, again = self.run_cli("prepare", str(self.clip), "low")
        self.assertEqual(code, 0)
        self.assertTrue(again["ok"])
        self.assertTrue(again["cached"])
        self.assertEqual(again["path"], str(paths["low"]))

    def test_fonte_pequena_nao_e_ampliada(self):
        code, data = self.run_cli("prepare", str(self.small), "high")
        self.assertEqual(code, 0, data)
        path = Path(data["path"])
        info = probe(path)
        video = next(s for s in info["streams"] if s["codec_type"] == "video")
        self.assertEqual((int(video["width"]), int(video["height"])), (320, 180))
        self.assertEqual(video["r_frame_rate"], "24/1")
        self.assertEqual(video["codec_name"], "h264")

    def test_mp4_compativel_toca_direto_e_conversao_preserva_som_opcional(self):
        source = self.root / "com som.mp4"
        subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-filter_threads", "1",
                        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=1",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.6",
                        "-c:v", "libx264", "-threads", "1", "-c:a", "aac", str(source)],
                       stdin=subprocess.DEVNULL, check=True, timeout=10)
        direct = wallpaper_video.prepare(str(source), "balanced", self.env)
        self.assertEqual(direct["route"], "direct")
        self.assertEqual(direct["path"], str(source))
        code, low = self.run_cli("prepare", str(source), "low")
        self.assertEqual(code, 0, low)
        self.assertNotEqual(low["path"], str(source))
        video, audio = probe(Path(low["path"]))["streams"]
        self.assertEqual(video["avg_frame_rate"], "24/1")
        self.assertAlmostEqual(float(video["duration"]), 1, delta=.05)
        self.assertEqual((audio["codec_name"], audio["channels"]), ("aac", 2))
        pcm = subprocess.check_output([FFMPEG, "-v", "error", "-i", low["path"], "-vn",
                                       "-ac", "1", "-f", "s16le", "-"],timeout=6)
        self.assertGreater(len(set(pcm[:24000])), 100)
        with patch.object(wallpaper_video, "probe_streams", side_effect=AssertionError("reprobe")):
            again = wallpaper_video.prepare(str(source), "low", self.env)
        self.assertTrue(again["cached"])
        self.assertEqual(again["path"], low["path"])

    def test_taxas_desconhecidas_ou_excessivas_nao_burlam_o_limite(self):
        stream = dict(codec_type="video", codec_name="h264", pix_fmt="yuv420p", width=640, height=360,
                      avg_frame_rate="24/1", r_frame_rate="24/1")
        for patch_data in [dict(avg_frame_rate="0/0"), dict(r_frame_rate="60/1"), dict(width=1024),
                           dict(avg_frame_rate="30/1"), dict(side_data_list=[dict(rotation=90)])]:
            with self.subTest(patch_data):
                self.assertEqual(wallpaper_video.playback_route(
                    "sample.mp4", wallpaper_video.QUALITY["low"], [dict(stream, **patch_data)]), "cpu")

    def test_audio_com_duracao_igual_e_copiado_sem_recodificar(self):
        video = dict(codec_type="video", duration="4")
        audio = dict(codec_type="audio", codec_name="aac", channels=2, duration="4.01")
        self.assertEqual(wallpaper_video.audio_options([video, audio]), ["-c:a", "copy"])
        self.assertEqual(wallpaper_video.audio_options([video]), ["-an"])
        for seconds in ("N/A", "nan", "-1", "inf", None):
            options = wallpaper_video.audio_options([dict(video, duration=seconds), audio])
            self.assertNotIn("copy", options)
            self.assertNotIn("-af", options)
            self.assertNotIn("-shortest", options)

    def test_audio_mais_longo_termina_com_a_imagem(self):
        source = self.root / "longo.mp4"
        subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-filter_threads", "1",
                        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=1",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                        "-c:v", "libx264", "-threads", "1", "-c:a", "aac", str(source)],
                       stdin=subprocess.DEVNULL, check=True, timeout=10)
        code, low = self.run_cli("prepare", str(source), "low")
        self.assertEqual(code, 0, low)
        video, audio = probe(Path(low["path"]))["streams"]
        self.assertAlmostEqual(float(video["duration"]), 1, delta=.05)
        self.assertAlmostEqual(float(audio["duration"]), 1, delta=.05)

    def test_cor_de_fonte_sd_no_cache_hd(self):
        # Same green as the WebM opened after fullscreen in the Hyprland test.
        # Merely relabeling BT.601 samples as BT.709 would darken this patch.
        source = self.root / "verde.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-filter_threads", "1", "-f", "lavfi",
                        "-i", "color=c=0x14be5b:size=320x180:rate=10", "-t", "1",
                        "-an", "-c:v", "libx264", "-threads", "1", "-colorspace", "smpte170m", str(source)],
                       stdin=subprocess.DEVNULL, timeout=10, check=True)
        code, data = self.run_cli("prepare", str(source), "high")
        self.assertEqual(code, 0, data)
        cached = Path(data["path"])
        self.assertEqual(probe(cached)["streams"][0]["color_space"], "bt709")
        rgb = subprocess.check_output(
            [FFMPEG, "-v", "error", "-threads", "1", "-filter_threads", "1", "-i", str(cached),
             "-vf", "crop=2:2,format=rgb24", "-frames:v", "1", "-f", "rawvideo", "-"],
            stdin=subprocess.DEVNULL, timeout=10)
        self.assertEqual(len(rgb), 12)
        for value, expected in zip(rgb[:3], (20, 190, 91)):
            self.assertLessEqual(abs(value - expected), 10, list(rgb[:3]))

    def test_mudanca_no_arquivo_invalida_o_cache(self):
        source = make_clip(self.root, "muda.mp4", 640, 360, 30, 0.5)
        code, first = self.run_cli("prepare", str(source), "low")
        self.assertEqual(code, 0, first)
        stat = source.stat()
        os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
        code, second = self.run_cli("prepare", str(source), "low")
        self.assertEqual(code, 0, second)
        self.assertFalse(second["cached"])
        self.assertNotEqual(first["path"], second["path"])

    def test_sem_ffmpeg_falha_fechado(self):
        with tempfile.TemporaryDirectory(prefix="ananta-wallpaper-sem-ffmpeg-") as name:
            env = {"HOME": name, "XDG_CACHE_HOME": name + "/cache"}
            with patch.object(wallpaper_video.binaries, "resolve", return_value=None):
                with self.assertRaises(wallpaper_video.Failure) as caught:
                    wallpaper_video.prepare(str(self.small), "low", env=env)
            self.assertEqual(str(caught.exception), "ffmpeg")
            cache = Path(name) / "cache" / "ananta" / "wallpapers"
            self.assertEqual(list(cache.glob("*.mp4")), [])

    def test_cache_recusa_symlink(self):
        with tempfile.TemporaryDirectory(prefix="ananta-wallpaper-link-") as name:
            base = Path(name)
            home = base / "home"
            (home / ".cache" / "ananta").mkdir(parents=True)
            target = base / "fora"
            target.mkdir()
            (home / ".cache" / "ananta" / "wallpapers").symlink_to(target)
            with self.assertRaises(wallpaper_video.Failure) as caught:
                wallpaper_video.prepare(str(self.small), "low", env={"HOME": str(home)})
            self.assertEqual(str(caught.exception), "cache")
            self.assertEqual(list(target.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
