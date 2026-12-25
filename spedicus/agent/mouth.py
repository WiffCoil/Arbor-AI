"""Speaking: his answers in a voice made on this computer, and nothing is sent anywhere.

The voices are Kokoro's, the ones that his videos have. One alone sounds like a newsreader, so each of these is a mixture of two,
a little slower, and softened. mouth_worker.py makes the sound.
"""
import json
import tempfile
from pathlib import Path

from .ear import Ear, EarError

# name on the page, how it sounds, the mixture, how fast, how much higher (a smaller creature), how much softer (0 to 1)
VOICES = {
    "willow": ("Willow", "Soft and warm. A woman, close by.", {"af_heart": 0.7, "af_nicole": 0.3}, 1.0, 1, 0.6),
    "june": ("June", "Friendly and bright. A woman who is about to laugh.", {"af_bella": 0.5, "af_heart": 0.5}, 0.98, 1, 0.4),
    "sage": ("Sage", "Calm and smooth. A man with time for you.", {"am_michael": 0.6, "am_fenrir": 0.4}, 0.95, 1, 0.5),
    "reed": ("Reed", "Deep and slow. A man on late-night radio.", {"am_michael": 0.5, "am_onyx": 0.5}, 0.92, 1, 0.5),
    "ivy": ("Ivy", "Gentle and British. A woman reading you a story.", {"bf_emma": 0.6, "bf_isabella": 0.4}, 0.92, 1, 0.6),
    "oliver": ("Oliver", "Dry and British. A man who has seen things.", {"bm_george": 0.6, "bm_lewis": 0.4}, 0.95, 1, 0.3),
    "inky": ("Inky", "Small and cheeky. What an octopus might sound like.", {"am_puck": 0.6, "af_sky": 0.4}, 1.0, 1.14, 0.4),
}


class Mouth(Ear):
    worker = Path(__file__).with_name("mouth_worker.py")
    needs = ("voice",)
    does = "speaking"

    def say(self, text, voice):
        """A WAV file as bytes, or None if there is nothing to say; then he is ready to speak."""
        if voice not in VOICES:
            raise EarError(f"There is no voice called {voice[:30]}. The voices are: {', '.join(VOICES)}.")
        mix, speed, pitch, soft = VOICES[voice][2:]
        with self.lock:
            self._start()
            if not text.strip():
                self._later()
                return None
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
                file = Path(temp) / "say.wav"
                self.program.stdin.write(json.dumps({"text": text[:3000], "mix": mix, "speed": speed, "pitch": pitch, "soft": soft, "file": str(file)}) + "\n")
                self.program.stdin.flush()
                self._answer(120)
                sound = file.read_bytes()
            self._later()
            return sound
