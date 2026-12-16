"""Only synthetic local containers. No media library or desktop access."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local_video


class LocalVideo(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.sample = b"\0\0\0\x18ftypisom" + bytes(30)

    def test_known_containers(self):
        for name, sample in [("Dança #1.MP4",self.sample),("film.m4v",self.sample),("clip.mov",self.sample),
                             ("film.MOV",b"\0\0\0\x10moov"+bytes(40)),
                             ("tile.webm",b"\x1aE\xdf\xa3\xdfB\x82\x84webm"+bytes(24)),
                             ("tile.mkv",b"\x1aE\xdf\xa3\xdfB\x82\x88matroska"+bytes(24)),
                             ("loop.ogv",b"OggS\0"+bytes(24)+b"\x80theora")]:
            with self.subTest(name=name):
                path = self.root/name
                path.write_bytes(sample)
                self.assertTrue(local_video.allowed(str(path)))

    def test_reject_urls_and_bad_components_before_opening(self):
        with patch("local_video.os.open",side_effect=AssertionError):
            for path in ("",None,"relative.mp4","//host/file.mp4","file:///x.mov","https://x/m.mp4",
                         "/a/../a.mov","/a//x.mp4","/a/./x.mp4","/x.txt","/x.m3u8","/x\x00.mp4","/x\n.mp4"):
                with self.subTest(path=path):
                    self.assertFalse(local_video.allowed(path))

    def test_reject_disguised_playlists_and_mismatched_headers(self):
        for name, contents in [("live.mp4",b"#EXTM3U\nhttps://example.invalid/live.mp4\n"),
                               ("bad.mov",b"file 'file:///x.mp4'"),("a.mkv",self.sample),
                               ("a.mp4",b""),("a.ogv",b"OggS"+bytes(8)+b"vorbis"),
                               ("html.webm",b"<html src='webm'>"),("large.mov",b"\xff"*4+b"ftyp"+bytes(12))]:
            path = self.root/name
            path.write_bytes(contents)
            self.assertFalse(local_video.allowed(str(path)))

    def test_reject_links_and_specials(self):
        good = self.root/"good.mp4"
        good.write_bytes(self.sample)
        (self.root/"alias.mp4").symlink_to(good)
        (self.root/"dir").symlink_to(self.root)
        (self.root/"dir.mp4").mkdir()
        os.mkfifo(self.root/"pipe.mp4")
        for name in ("alias.mp4","dir/good.mp4","dir.mp4","pipe.mp4","missing.mp4"):
            self.assertFalse(local_video.allowed(str(self.root/name)))


if __name__ == "__main__":
    unittest.main()

