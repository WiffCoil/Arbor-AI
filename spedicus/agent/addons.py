"""Extra parts that are fetched the first time they are needed.

Each goes into its own folder in Spedicus's data folder, never into the
user's Python, and is used by a separate short-lived program (the
*_worker.py files). Deleting the addons folder removes them all.
"""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from . import guard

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


class AddonError(Exception):
    pass


def run(argv, stopping, timeout=600, folder=None, both=False):
    """Run a program to its end, or until the user presses Stop. Returns what it printed,
    or with `both` also its messages."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as problems:
        process = subprocess.Popen([str(a) for a in argv], stdin=subprocess.DEVNULL, stdout=out, stderr=out if both else problems, cwd=folder,
                                   creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
        guard.started.add(process.pid)
        deadline = time.monotonic() + timeout
        while process.poll() is None:
            late = time.monotonic() > deadline
            if stopping.is_set() or late:
                process.kill()
                process.wait()
                guard.started.discard(process.pid)
                raise AddonError("Took too long." if late else "Stopped by the user.")
            time.sleep(0.05)
        guard.started.discard(process.pid)
        out.seek(0), problems.seek(0)
        if process.returncode:
            raise AddonError((out if both else problems).read().decode("utf-8", "replace").strip()[-600:] or "It failed without saying why.")
        return out.read().decode("utf-8", "replace")


def _download(address, target, expected, stopping):
    digest = hashlib.sha256()
    with urllib.request.urlopen(address, timeout=60) as source, open(target, "wb") as out:
        while piece := source.read(1 << 18):
            if stopping.is_set():
                raise AddonError("Stopped by the user.")
            digest.update(piece)
            out.write(piece)
    if digest.hexdigest() != expected:
        raise AddonError(f"{target.name} did not arrive as expected, so it was thrown away. Try again.")


def get(home, name, stopping, online=True, tell=lambda text: None):
    """Return the folder of an addon, installing it first if it is not there."""
    wanted, base = ADDONS[name], Path(home) / "addons"
    # The versions are in the name, so an update installs afresh.
    stamp = hashlib.sha256(repr((wanted["packages"], wanted["files"], sys.version_info[:2])).encode()).hexdigest()[:8]
    folder = base / f"{name}-{stamp}"
    if folder.exists():
        return folder
    if not online:
        raise AddonError(f"This needs the {wanted['about']}, which is not installed, and Spedicus is offline.")
    tell(f"Installing the {wanted['about']}. This happens once.")
    base.mkdir(parents=True, exist_ok=True)
    draft = Path(tempfile.mkdtemp(prefix="new-", dir=base))
    try:
        run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-warn-script-location",
             "--only-binary", ":all:", "--target", draft, *wanted["packages"]], stopping, 1200)
        for file, digest in wanted["files"].items():
            _download(VOICES + file, draft / file, digest, stopping)
        draft.rename(folder)
    except (OSError, AddonError) as exc:
        raise AddonError(f"Could not install the {wanted['about']}: {exc}") from exc
    finally:
        shutil.rmtree(draft, ignore_errors=True)
    return folder


def work(folder, worker, *args, stopping, timeout=600):
    """Run one of the *_worker.py programs with an addon available to it."""
    return run([sys.executable, "-X", "utf8", Path(__file__).with_name(f"{worker}_worker.py"), folder, *args],
               stopping, timeout)
