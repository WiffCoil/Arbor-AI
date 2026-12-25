"""Fetches the voices the way Spedicus does and records one line. Then it has to hear its own words. Says which Python did it.

python scripts/try_voice.py FOLDER
"""
import json
import sys
import threading
import types
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spedicus.agent import addons, ear  # noqa: E402

home, stopping = Path(sys.argv[1]).resolve(), threading.Event()
out = home / "out"
out.mkdir(parents=True, exist_ok=True)
folder = addons.get(home, "voice", stopping, True, lambda text: None)
job = out / "job.json"
job.write_text(json.dumps({"voice": "af_heart", "speed": 1.0, "lines": ["The voices work on this computer."]}), encoding="utf-8")
addons.work(folder, "voice", job, out, stopping=stopping)
sounds = list(out.glob("*.wav"))
with wave.open(str(sounds[0])) as sound:
    seconds = sound.getnframes() / sound.getframerate()
print(f"This is Python {sys.version.split()[0]}. {addons._python(folder)} recorded {seconds:.1f} seconds.")
him = ear.Ear(types.SimpleNamespace(home=home, online=True))
heard = him.hear(sounds[0].read_bytes())
him.close()
print(f"Heard: {heard}")
sys.exit(not (1 < seconds < 6 and "voices work on this computer" in heard.lower()))
