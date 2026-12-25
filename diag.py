import json, os, shutil, subprocess, sys, threading
from pathlib import Path
sys.path.insert(0, ".")
from spedicus.agent import addons
home = Path(os.environ["RUNNER_TEMP"]) / "voice \u00e9"
home.mkdir()
folder = addons.get(home, "voice", threading.Event(), True, print)
out = home / "out"; out.mkdir()
(out / "job.json").write_text(json.dumps({"voice": "af_heart", "speed": 1.0, "lines": ["The voices work."]}))
worker = Path("spedicus/agent/voice_worker.py").read_text(encoding="utf-8")
kokoro = "    kokoro = Kokoro("
start = """    from phonemizer.backend.espeak import api
"""
ways = {
 "as it is": worker,
 "argument": worker.replace(kokoro, start + "    api.EspeakAPI._data_path_argument = staticmethod(lambda *a: b'.')\n" + kokoro, 1),
 "say": worker.replace(kokoro, start + "    old = api.EspeakAPI._data_path_argument\n    def tell(*a):\n        got = old(*a); print('GIVEN', got, os.getcwd(), os.environ.get('ESPEAK_DATA_PATH'), file=sys.stderr); return got\n    api.EspeakAPI._data_path_argument = staticmethod(tell)\n" + kokoro, 1),
 "none": worker.replace(kokoro, start + "    api.EspeakAPI._data_path_argument = staticmethod(lambda *a: None)\n" + kokoro, 1),
}
for name, text in ways.items():
    Path("w.py").write_text(text, encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", "w.py", str(folder), str(out / "job.json"), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("CASE", name, r.returncode, r.stdout[-120:].strip(), "|", " ".join(r.stderr.split())[-420:], flush=True)
