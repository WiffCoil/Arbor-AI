import json, os, subprocess, sys, threading
from pathlib import Path
sys.path.insert(0, ".")
from spedicus.agent import addons
home = Path(os.environ["RUNNER_TEMP"]) / "plain"
home.mkdir()
folder = addons.get(home, "voice", threading.Event(), True, print)
print("folder", folder)
data = folder / "espeakng_loader" / "espeak-ng-data"
print("data there", data.is_dir(), (data / "phontab").is_file(), len(list(data.rglob("*"))))
ACCENT = Path(os.environ["RUNNER_TEMP"]) / "voice \u00e9"
import shutil
shutil.copytree(folder, ACCENT / "v")
TEST = r'''
import ctypes, os, sys
from pathlib import Path
where, how = Path(sys.argv[1]), sys.argv[2]
load = where / "espeakng_loader"
if how.startswith("short"):
    os.chdir(load)
path = {"full": str(load / "espeak-ng-data"), "short": "espeak-ng-data", "short-parent": ".", "full-parent": str(load), "full-slash": (load / "espeak-ng-data").as_posix(), "short-env": None}[how]
if how == "short-env":
    os.environ["ESPEAK_DATA_PATH"] = "."
lib = ctypes.cdll.LoadLibrary(str(load / "espeak-ng.dll"))
print("rate", lib.espeak_Initialize(2, 0, path and path.encode(), 0), flush=True)
'''
Path("t.py").write_text(TEST)
for where in (folder, ACCENT / "v"):
    for how in ("full", "short", "short-parent", "full-parent", "full-slash", "short-env"):
        r = subprocess.run([sys.executable, "-X", "utf8", str(Path("t.py").resolve()), str(where), how], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print("CASE", "accent" if "\u00e9" in str(where) else "plain", how, "->", r.returncode, r.stdout.strip(), r.stderr.strip()[-200:])
for where in (folder, ACCENT / "v"):
    out = Path(os.environ["RUNNER_TEMP"]) / "out"
    out.mkdir(exist_ok=True)
    (out / "job.json").write_text(json.dumps({"voice": "af_heart", "speed": 1.0, "lines": ["The voices work."]}))
    r = subprocess.run([sys.executable, "-X", "utf8", "spedicus/agent/voice_worker.py", str(where), str(out / "job.json"), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("CASE whole", where.parent.name, r.returncode, r.stdout[-200:], r.stderr[-1200:])
