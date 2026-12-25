from pathlib import Path
from unittest import mock

from spedicus.agent import ear, media
from tests.test_agent import Base

INFO = """Input #0, mov, from 'x.mov':
  Duration: 00:01:02.50, start: 0.000000, bitrate: 900 kb/s
  Stream #0:0[0x1](und): Video: h264 (High) (avc1 / 0x31637661), yuv420p, 1920x1080, 30 fps
  Stream #0:1[0x2](und): Audio: aac (LC) (mp4a / 0x6134706D), 44100 Hz, stereo
Output #0, null, to 'pipe:':"""


class MediaTests(Base):
    def setUp(self):
        super().setUp()
        self.box.tell = lambda text: None
        self.looked = []
        self.box.looker = lambda picture, question: self.looked.append((picture, question)) or f"Picture {len(self.looked)}."

    def file(self, name):
        path = self.box.folder / name
        path.write_bytes(b"\0data")
        return path

    def test_a_video_is_watched_and_heard(self):
        self.file("x.mov")
        with mock.patch.object(media.Media, "_ffmpeg", lambda *a, **k: INFO), \
                mock.patch.object(media.Media, "pictures", lambda *a: [(5.0, b"A"), (65.0, b"B")]), \
                mock.patch.object(media.Media, "words", lambda *a: [(0, "Hello there."), (25, "Goodbye.")]):
            text = self.ok("look_at", path="x.mov", question="who is in it")
        self.assertIn("x.mov: 1:02 long, 1920 x 1080 pixels", text)
        self.assertIn("[1:05] Picture 2.", text)
        self.assertIn("[0:25] Goodbye.", text)
        self.assertIn("who is in it", self.looked[0][1])

    def test_a_recording_is_only_heard_and_problems_are_said(self):
        self.file("song.mp3")
        with mock.patch.object(media.Media, "_ffmpeg", lambda *a, **k: INFO), mock.patch.object(media.Media, "words", lambda *a: []):
            self.assertIn("Nobody speaks", self.ok("look_at", path="song.mp3"))
        self.assertFalse(self.looked)
        with mock.patch.object(media.Media, "_ffmpeg", lambda *a, **k: INFO), mock.patch.object(media.Media, "words", side_effect=ear.EarError("No internet.")):
            self.assertIn("could not be written down: No internet.", self.ok("look_at", path="song.mp3"))
        self.file("thing.blend")
        self.assertIn("cannot open .blend", self.bad("look_at", path="thing.blend"))

    def test_common_kinds_are_known(self):
        for name in "jpg jpeg png webp heic heif avif bmp tiff".split():
            self.assertIn("." + name, media.PHOTOS)
        for name in "mp4 mov mkv webm avi wmv flv m4v mpg 3gp gif".split():
            self.assertIn("." + name, media.VIDEOS)

    def test_the_real_thing(self):
        """Installs the video editor, so it needs the internet. Makes files of many kinds and opens them."""
        self.box.online = True
        seen, here = media.Media(self.box), self.box.folder
        for name in ("a.mp4", "a.mov", "a.mkv", "a.avi", "a.wmv", "a.webm", "a.gif"):
            sound = [] if name == "a.gif" else ["-f", "lavfi", "-i", "sine=300:d=3"]
            seen._ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x240:r=10:d=3", *sound, "-t", 3, name, folder=here)
            about = seen.about(here / name)
            self.assertEqual((round(about["seconds"]), about["size"], about["sound"]), (3, (320, 240), name != "a.gif"), name)
            shown = seen.pictures(here / name, about["seconds"])
            self.assertEqual((len(shown), shown[0][1][:2]), (3, b"\xff\xd8"), name)
        for name in ("p.bmp", "p.tiff", "p.avif"):
            seen._ffmpeg("-f", "lavfi", "-i", "testsrc=s=2600x1300", "-frames:v", 1, name, folder=here)
            png = seen.photo(here / name)
            self.assertEqual((png[:4], int.from_bytes(png[16:20], "big")), (b"\x89PNG", 2048), name)
        self.assertTrue(self.box.as_png(here / "p.bmp").is_file())
        with self.assertRaisesRegex(media.MediaError, "damaged"):
            seen.about(self.file("broken.mp4"))
        Path(here / "list.mp4").write_text("#EXTM3U\n#EXTINF:1,\nhttp://127.0.0.1:9/x.ts\n")  # A playlist in disguise opens no address.
        with self.assertRaises(media.MediaError):
            seen.about(here / "list.mp4")
