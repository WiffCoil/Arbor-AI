"""Extra parts that are fetched the first time they are needed.

Each goes into its own folder in Spedicus's data folder, never into the
user's Python, and is used by a separate short-lived program (the
*_worker.py files). Deleting the addons folder removes them all.
"""
import atexit
import hashlib
import http.client
import os
import shutil
import platform
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import guard
from .transfers import Transfer

VOICES = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
ADDONS = {
    "pdf": {"about": "PDF reader, 4 MB", "packages": ["pypdfium2==5.16.0"], "files": {}},
    "video": {"about": "video editor FFmpeg, 30 MB", "packages": ["imageio-ffmpeg==0.8.2"], "files": {}},
    "scenes": {"about": "drawing tools, 9 MB", "packages": [
        "pillow==12.3.0", "rlottie-python==1.3.8", "resvg-py==0.5.0"], "files": {}},
    "voice": {"about": "Kokoro voices, 170 MB", "packages": ["kokoro-onnx==0.6.1"], "files": {
        "kokoro-v1.0.int8.onnx": "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
        "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"}},
}
WINDOWS = sys.platform == "win32"
PAINT = "https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1288-addada6/sd-master-addada6-bin-"
# For each kind of computer: a zip and its fingerprint.
ADDONS["paint"] = {"about": "picture program stable-diffusion.cpp, 33 MB", "packages": [], "files": {}, "zip": {
    "win32": (PAINT + "win-vulkan-x64.zip", "0dcd9653125f842912ee925caa1b2f483f1494934fcc5aff9709dcedc55032a0"),
    "linux": (PAINT + "Linux-Ubuntu-24.04-x86_64-vulkan.zip",
              "c2eec01e4a797e1c1d07d6cf14f020d012c68f7ecfa1211835f2eb4050bae503")}.get(sys.platform, ())}
CHROME = "https://storage.googleapis.com/chrome-for-testing-public/143.0.7499.40/"
ADDONS["stage"] = {"about": "cartoon stage (Chrome without a window), 110 MB", "packages": [], "files": {}, "zip": {
    "win32": (CHROME + "win64/chrome-headless-shell-win64.zip", "67e48f40c732bff9a7b3e4aec9886e61f8b75b4fee83ac7e179d3344909696e0"),
    "linux": (CHROME + "linux64/chrome-headless-shell-linux64.zip", "30a1a2545fb99b76d213e3afe0e25c51bef05e2fbe970f2c0f604eeec153294a"),
    "darwin": (CHROME + "mac-arm64/chrome-headless-shell-mac-arm64.zip", "ac928a69b720d75c7fcf18a1f1dfde2ce37e4c525ba48d8810ef4c51391fd945")
    if platform.machine() == "arm64" else
    (CHROME + "mac-x64/chrome-headless-shell-mac-x64.zip", "ed68e639d6b3791efef347d5eca4c3f824d3092f423fa27f2240ffc85d40a456"),
}.get(sys.platform, ())}
# Large files: name, address, fingerprint, bytes. A broken download carries on where it stopped.
ADDONS["paint-model"] = {"about": "picture model FLUX.2 klein", "packages": [], "files": {}, "large": [
    ("picture.gguf", "https://huggingface.co/leejet/FLUX.2-klein-4B-GGUF/resolve/3b1f5a9dc3abb32238b053aeb3d823c30afdacbd/"
     "flux-2-klein-4b-Q4_0.gguf", "d1023499ef3f2f82ff7c50e6778495195c1b6cc34835741778868428111f9ff4", 2460378560),
    ("words.gguf", "https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/22c9fc8a8c7700b76a1789366280a6a5a1ad1120/"
     "Qwen3-4B-Q4_K_M.gguf", "f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a", 2497281312),
    ("colors.safetensors", "https://huggingface.co/black-forest-labs/FLUX.2-small-decoder/resolve/"
     "a3efc24f613ef42d9428af62fdbd6f5fd8856c4a/full_encoder_small_decoder.safetensors",
     "ea4273f02d1fafbf8e1d1c2cf6018ed8748652eb0bf34f2dd91171f16f15ab62", 249519092)]}

ENLARGE = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-"
ADDONS["enlarge"] = {"about": "picture enlarger Real-ESRGAN, 45 MB", "packages": [], "files": {}, "zip": {
    "win32": (ENLARGE + "windows.zip", "abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d"),
    "linux": (ENLARGE + "ubuntu.zip", "e5aa6eb131234b87c0c51f82b89390f5e3e642b7b70f2b9bbe95b6a285a40c96")}.get(sys.platform, ())}
ADDONS["finder"] = {"about": "photo finder YOLOX, 70 MB", "packages": ["onnxruntime==1.23.2", "numpy==2.2.6", "pillow==12.3.0"], "files": {
    "yolox_s.onnx": "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"},
    "from": "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/"}
EAR = "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/resolve/c71fb9dd741f3f98f5149db796c59affd29341f3/"
ADDONS["ear"] = {"about": "listening program sherpa-onnx, 35 MB", "packages": ["sherpa-onnx==2.0.4", "numpy==2.2.6"], "files": {}}
ADDONS["ear-model"] = {"about": "speech model Parakeet", "packages": [], "files": {}, "large": [
    ("encoder.int8.onnx", EAR + "encoder.int8.onnx", "928beda4b0aeebed5f577a60d7047a798228073fc3d32782ed3e7526f5760353", 652282309),
    ("decoder.int8.onnx", EAR + "decoder.int8.onnx", "4d097bae3bac5c96018d5293ba39f1b657296102b142affda40378f38b020f41", 7257753),
    ("joiner.int8.onnx", EAR + "joiner.int8.onnx", "77a29f3e5ac7d37074e0af465391b80f314015d5b97f0f90c6c7767f1d56f428", 1739080),
    ("tokens.txt", EAR + "tokens.txt", "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d", 9384)]}
# A Python of Spedicus's own. The voices and the photo finder do not exist for Python 3.14 and later, so on a PC with a
# newer one, the parts that come as Python packages run with this.
NEWEST = (3, 13)
PORTABLE = "https://github.com/astral-sh/python-build-standalone/releases/download/20260718/cpython-3.13.14%2B20260718-"
ADDONS["python"] = {"about": "helper Python 3.13, 25 MB", "packages": [], "files": {}, "tar": {
    "win32": (PORTABLE + "x86_64-pc-windows-msvc-install_only_stripped.tar.gz", "91ea0cd883295458fa766eae36241df3ecc21f7029814189707d54b450e55c69"),
    "linux": (PORTABLE + "x86_64-unknown-linux-gnu-install_only_stripped.tar.gz", "571a710c62520b26dbadbd16e8850e24565c01dea94440223bc16caa21614021"),
    "darwin": (PORTABLE + "aarch64-apple-darwin-install_only_stripped.tar.gz", "06469835e1b0f73bcdb6c498a1d60ce579cc43a980754490a6f1e30062f43850")
    if platform.machine() == "arm64" else
    (PORTABLE + "x86_64-apple-darwin-install_only_stripped.tar.gz", "93ec3863e3265ed87382a9216d2e973b47ab7ef330b496c0249bfc2bfc164cee"),
}.get(sys.platform, ())}


class AddonError(Exception):
    pass


def _stamp(wanted):
    """The versions are in the name of the folder, so an update installs afresh."""
    return hashlib.sha256(repr((wanted["packages"], wanted["files"], min(sys.version_info[:2], NEWEST)) if wanted["packages"] else
                               (wanted.get("zip") or wanted.get("tar"), wanted.get("large"))).encode()).hexdigest()[:8]


def _python(folder):
    """The Python that an addon with packages was made for: this one, or Spedicus's own if this one is too new."""
    if sys.version_info[:2] <= NEWEST:
        return sys.executable
    own = folder.parent / f"python-{_stamp(ADDONS['python'])}" / "python"
    return own / ("python.exe" if WINDOWS else "bin/python3")


def end(process):
    """End a program and everything it started. The browsers that draw a film would otherwise go on by themselves."""
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=10)


running = set()  # What still runs when Spedicus itself is closed ends with it.
atexit.register(lambda: [end(process) for process in list(running)])


def run(argv, stopping, timeout=600, folder=None, both=False, watched=True):
    """Run a program to its end, or until the user presses Stop. Returns what it printed,
    or with `both` also its messages. One that is not `watched` may use a lot of memory."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as problems:
        process = subprocess.Popen([str(a) for a in argv], stdin=subprocess.DEVNULL, stdout=out, stderr=out if both else problems, cwd=folder,
                                   **{"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {"start_new_session": True})
        running.add(process)
        if watched:
            guard.started.add(process.pid)
        try:
            deadline = time.monotonic() + timeout
            while process.poll() is None:
                late = time.monotonic() > deadline
                if stopping.is_set() or late:
                    end(process)
                    raise AddonError("Took too long." if late else "Stopped by the user.")
                time.sleep(0.05)
        finally:
            running.discard(process)
            guard.started.discard(process.pid)
        out.seek(0), problems.seek(0)
        if process.returncode:
            raise AddonError((out if both else problems).read().decode("utf-8", "replace").strip()[-600:] or "It failed without saying why.")
        return out.read().decode("utf-8", "replace")


def _settle(draft, folder):
    """Give a finished folder its name. Virus scanners hold on to new files for a moment."""
    for attempt in range(10):
        try:
            return draft.rename(folder)
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(1)


def _download(address, target, expected, stopping, title):
    digest = hashlib.sha256()
    with Transfer(title, address.rsplit("/", 1)[1]) as shown, urllib.request.urlopen(address, timeout=60) as source, open(target, "wb") as out:
        shown.total = int(source.headers.get("Content-Length") or 0)
        while piece := source.read(1 << 18):
            if stopping.is_set():
                raise AddonError("Stopped by the user.")
            digest.update(piece)
            out.write(piece)
            shown.add(len(piece))
        if digest.hexdigest() != expected:
            raise AddonError(f"{target.name} did not arrive as expected, so it was thrown away. Try again.")


def _download_large(address, target, expected, size, stopping, shown):
    """Fetch a file of several GB. What has arrived stays, for the next try."""
    part = target.with_name(target.name + ".part")
    for attempt in range(6):
        have = part.stat().st_size if part.exists() else 0
        if have >= size:
            break
        try:
            request = urllib.request.Request(address, headers={"Range": f"bytes={have}-"} if have else {})
            with urllib.request.urlopen(request, timeout=60) as source, open(
                    part, "ab" if source.status == 206 else "wb") as out:
                have = out.tell()
                shown.mark = time.monotonic(), have  # What was there already does not count as speed.
                while piece := source.read(1 << 20):
                    if stopping.is_set():
                        raise AddonError("Stopped by the user. What has arrived is kept.")
                    out.write(piece)
                    have += len(piece)
                    shown.at(have)
        except (OSError, http.client.HTTPException) as exc:
            if attempt == 5 or isinstance(exc, urllib.error.HTTPError) and exc.code < 500 and exc.code != 429:
                raise AddonError(f"{exc}. What has arrived is kept, so ask again to carry on.") from exc
            stopping.wait(2 ** attempt)
    shown.at(size)
    shown.checking()
    digest = hashlib.sha256()
    with open(part, "rb") as file:
        while piece := file.read(1 << 22):
            digest.update(piece)
    if digest.hexdigest() != expected:
        part.unlink()
        raise AddonError(f"{target.name} did not arrive as expected, so it was thrown away. Try again.")
    part.replace(target)


def _title(wanted):
    """"picture program stable-diffusion.cpp, 33 MB" is "Picture program stable-diffusion.cpp"."""
    name = wanted["about"].split(", ")[0]
    return name[0].upper() + name[1:]


def _get_large(folder, wanted, stopping, tell):
    draft = folder.with_name(folder.name + ".part")
    draft.mkdir(parents=True, exist_ok=True)
    missing = [f for f in wanted["large"] if not (draft / f[0]).exists()]
    need = sum(f[3] for f in missing) - sum(p.stat().st_size for p in draft.glob("*.part"))
    free = shutil.disk_usage(draft).free
    if free < need + 2_000_000_000:
        raise AddonError(f"The {wanted['about']} needs {need / 1e9 + 2:.0f} GB of free disk space, and there is {free / 1e9:.0f} GB.")
    tell(f"Downloading the {wanted['about']}, {need / 1e9:.1f} GB. This happens once and can take a while.")
    for number, (name, address, digest, size) in enumerate(wanted["large"], 1):
        if (name, address, digest, size) in missing:
            title = f"{_title(wanted)}, file {number} of {len(wanted['large'])}"
            with Transfer(title, address.rsplit("/", 1)[1], size) as shown:
                _download_large(address, draft / name, digest, size, stopping, shown)
    _settle(draft, folder)
    return folder


def get(home, name, stopping, online=True, tell=lambda text: None):
    """Return the folder of an addon, installing it first if it is not there."""
    wanted, base = ADDONS[name], Path(home) / "addons"
    folder = base / f"{name}-{_stamp(wanted)}"
    if folder.exists() and (not wanted["packages"] or Path(_python(folder)).exists()):
        return folder
    if not online:
        raise AddonError(f"This needs the {wanted['about']}, which is not installed, and Spedicus is offline.")
    if not wanted.get("zip", True) or not wanted.get("tar", True):
        raise AddonError(f"There is no {wanted['about']} for this kind of computer yet.")
    if "large" in wanted:
        try:
            return _get_large(folder, wanted, stopping, tell)
        except OSError as exc:
            raise AddonError(f"Could not install the {wanted['about']}: {exc}") from exc
    if wanted["packages"] and sys.version_info[:2] > NEWEST:
        get(home, "python", stopping, online, tell)
        if folder.exists():
            return folder
    tell(f"Installing the {wanted['about']}. This happens once.")
    base.mkdir(parents=True, exist_ok=True)
    draft = Path(tempfile.mkdtemp(prefix="new-", dir=base))
    try:
        if wanted["packages"]:
            with Transfer(_title(wanted), ", ".join(wanted["packages"]).replace("==", " ")):  # pip does not say how far it is.
                run([_python(folder), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-warn-script-location",
                     "--only-binary", ":all:", "--target", draft, *wanted["packages"]], stopping, 1200)
        for file, digest in wanted["files"].items():
            _download(wanted.get("from", VOICES) + file, draft / file, digest, stopping, _title(wanted))
        if "zip" in wanted:
            _download(wanted["zip"][0], draft / "it.zip", wanted["zip"][1], stopping, _title(wanted))
            with zipfile.ZipFile(draft / "it.zip") as packed:
                packed.extractall(draft)
            (draft / "it.zip").unlink()
            for file in draft.rglob("*"):
                file.chmod(0o755)
        if "tar" in wanted:
            _download(wanted["tar"][0], draft / "it.tar.gz", wanted["tar"][1], stopping, _title(wanted))
            with tarfile.open(draft / "it.tar.gz") as packed:
                packed.extractall(draft, filter="data")
            (draft / "it.tar.gz").unlink()
        _settle(draft, folder)
    except (OSError, zipfile.BadZipFile, tarfile.TarError, AddonError) as exc:
        raise AddonError(f"Could not install the {wanted['about']}: {exc}") from exc
    finally:
        shutil.rmtree(draft, ignore_errors=True)
    return folder


def work(folder, worker, *args, stopping, timeout=600):
    """Run one of the *_worker.py programs with an addon available to it."""
    own = any(folder.name.startswith(f"{name}-") for name, addon in ADDONS.items() if addon["packages"])
    return run([_python(folder) if own else sys.executable, "-X", "utf8", Path(__file__).with_name(f"{worker}_worker.py"), folder, *args],
               stopping, timeout)
