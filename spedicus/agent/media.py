"""Opens nearly every kind of photo, video and sound, so that he can look at it and listen to it.

FFmpeg turns what the model cannot see into what it can: any photo into a PNG, and a video into some of its pictures. What is
said in a video or a recording is written down by the same program that hears the user talk (ear.py). Everything stays on this computer.
"""
import re
import tempfile
from pathlib import Path

from . import addons, ear

READY = (".jpg", ".jpeg", ".png", ".webp")  # The model takes these as they are.
PHOTOS = (*READY, ".heic", ".heif", ".avif", ".jxl", ".bmp", ".tif", ".tiff", ".ico", ".tga", ".psd", ".jp2", ".ppm", ".pgm", ".dds", ".exr", ".hdr", ".qoi",
          ".jfif", ".dng")
VIDEOS = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".f4v", ".mpg", ".mpeg", ".m2v", ".3gp", ".3g2", ".ts", ".mts", ".m2ts", ".vob",
          ".ogv", ".mxf", ".asf", ".divx", ".rm", ".rmvb", ".gif", ".apng")
SOUNDS = (".mp3", ".wav", ".m4a", ".m4b", ".aac", ".flac", ".ogg", ".oga", ".opus", ".wma", ".aif", ".aiff", ".amr", ".ac3", ".mka", ".caf")
MOST = 12  # Pictures of one video. Each takes the model a second or two on a graphics card.
PIECE = 25  # Seconds of sound that are written down at once.
LONGEST = 3600  # Seconds of sound. An hour of talk is more than he can read in one go anyway.
SEEN = "This is one moment of a video. Say in at most 45 words what is seen: who or what, what they do, where. Copy any text that can be read. No guesses about the rest."


class MediaError(Exception):
    pass


class Media:
    def __init__(self, box):
        self.box = box

    def _ffmpeg(self, *args, folder=None, fails=True):
        addon = addons.get(self.box.home, "video", self.box.stopping, self.box.online, self.box.tell)
        program = next(p for p in (addon / "imageio_ffmpeg" / "binaries").iterdir() if p.name.startswith("ffmpeg"))
        # Only files: a playlist from a stranger must not make it open an address.
        try:
            return addons.run([program, "-hide_banner", "-nostdin", "-y", "-protocol_whitelist", "file,pipe,data", *args], self.box.stopping, 900, folder, True)
        except addons.AddonError as exc:
            if fails or self.box.stopping.is_set():
                raise MediaError(f"This file could not be opened. {str(exc)[-200:]}") from exc
            return str(exc)

    def photo(self, file):
        """The bytes of a photo in a form that the model can see, not larger than it needs."""
        if file.suffix.lower() in READY:
            return file.read_bytes()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            # In two steps: a photo from a phone is put together from tiles, and then nothing else can be done to it.
            self._ffmpeg("-i", file, "-frames:v", 1, "-compression_level", 1, "whole.png", folder=temp)
            self._ffmpeg("-i", "whole.png", "-vf", "scale=2048:2048:force_original_aspect_ratio=decrease:force_divisible_by=2" if self._large(Path(temp) / "whole.png")
                         else "null", "seen.png", folder=temp)
            return (Path(temp) / "seen.png").read_bytes()

    @staticmethod
    def _large(png):
        with open(png, "rb") as file:
            start = file.read(24)
        return max(int.from_bytes(start[16:20], "big"), int.from_bytes(start[20:24], "big")) > 2048

    def about(self, file):
        """{"seconds", "size", "sound"} of a video or a recording."""
        said = self._ffmpeg("-i", file, "-map", "0", "-c", "copy", "-t", 0, "-f", "null", "-", fails=False)
        said = said.split("Output #0")[0]
        if "Stream #" not in said:
            raise MediaError(f"There is no picture and no sound in {file.name}, or the file is damaged.")
        long = re.search(r"Duration: (\d+):(\d+):([\d.]+)", said)
        size = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", said)
        return {"seconds": int(long[1]) * 3600 + int(long[2]) * 60 + float(long[3]) if long else 0,
                "size": (int(size[1]), int(size[2])) if size else None, "sound": "Audio:" in said}

    def pictures(self, file, seconds, most=MOST):
        """[(second, JPEG)] from a video, spread evenly."""
        count = max(1, min(most, round(seconds / 4) + 2)) if seconds > 0.5 else 1
        shown = []
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            for n in range(count):
                at = seconds * (n + 0.5) / count if count > 1 else 0
                self._ffmpeg("-ss", f"{at:.2f}", "-i", file, "-frames:v", 1, "-vf", "scale=768:768:force_original_aspect_ratio=decrease", "-q:v", 3, f"{n}.jpg",
                             folder=temp, fails=False)
                made = Path(temp) / f"{n}.jpg"
                if made.is_file():
                    shown.append((at, made.read_bytes()))
        if not shown:
            raise MediaError(f"No picture could be taken from {file.name}.")
        return shown

    def words(self, file, seconds):
        """[(second, what is said)]. Empty if nobody speaks."""
        said, hearing = [], ear.Ear(self.box)
        hearing.stopping = self.box.stopping
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            self._ffmpeg("-i", file, "-t", LONGEST, "-vn", "-ac", 1, "-ar", 16000, "-f", "segment", "-segment_time", PIECE, "%04d.wav", folder=temp)
            pieces = sorted(Path(temp).glob("*.wav"))
            try:
                self.box.tell("Listening to what is said.")
                for n, piece in enumerate(pieces):
                    if self.box.stopping.is_set():
                        raise MediaError("Stopped by the user.")
                    if n and not n % 8:
                        self.box.tell(f"Listening: minute {n * PIECE // 60} of {round(min(seconds, LONGEST) / 60)}.")
                    text = hearing.hear(piece.read_bytes()).strip()
                    if text:
                        said.append((n * PIECE, text))
            finally:
                hearing.close()
        return said

    def watch(self, file, question=""):
        """What is seen and said in a video or a recording, as text with times."""
        about = self.about(file)
        seconds, parts, notes = about["seconds"], [], []
        head = f"{file.name}: {clock(seconds)} long" + (f", {about['size'][0]} x {about['size'][1]} pixels" if about["size"] else "") + (
            "" if about["sound"] else ", without sound")
        if about["size"] and file.suffix.lower() not in SOUNDS:  # A song often has a picture of its cover in it.
            shown = self.pictures(file, seconds)
            for n, (at, picture) in enumerate(shown, 1):
                if self.box.stopping.is_set():
                    raise MediaError("Stopped by the user.")
                self.box.tell(f"Looking at picture {n} of {len(shown)}.")
                text = " ".join(self.box.looker(picture, SEEN + (f" The user wants to know: {question}" if question else "")).split())
                parts.append(f"[{clock(at)}] {text}")
            parts = ["What is seen:", *parts]
        if about["sound"]:
            try:
                said = self.words(file, seconds)
                parts += ["What is said:", *(f"[{clock(at)}] {text}" for at, text in said)] if said else ["Nobody speaks in it; there may be music or sounds."]
            except (ear.EarError, addons.AddonError) as exc:
                notes.append(f"What is said could not be written down: {exc}")
        return "\n".join([head, *parts, *notes])


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"
