"""Extra parts that are fetched the first time they are needed.

Each goes into its own folder in Spedicus's data folder, never into the
user's Python, and is used by a separate short-lived program (the
*_worker.py files). Deleting the addons folder removes them all.
"""
import hashlib
import http.client
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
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
PAINT = "https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1288-addada6/sd-master-addada6-bin-"
# For each kind of computer: a zip and its fingerprint.
ADDONS["paint"] = {"about": "picture program stable-diffusion.cpp, 33 MB", "packages": [], "files": {}, "zip": {
    "win32": (PAINT + "win-vulkan-x64.zip", "0dcd9653125f842912ee925caa1b2f483f1494934fcc5aff9709dcedc55032a0"),
    "linux": (PAINT + "Linux-Ubuntu-24.04-x86_64-vulkan.zip",
              "c2eec01e4a797e1c1d07d6cf14f020d012c68f7ecfa1211835f2eb4050bae503")}.get(sys.platform, ())}
# Large files: name, address, fingerprint, bytes. A broken download carries on where it stopped.
ADDONS["paint-model"] = {"about": "picture model FLUX.2 klein", "packages": [], "files": {}, "large": [
    ("picture.gguf", "https://huggingface.co/leejet/FLUX.2-klein-4B-GGUF/resolve/3b1f5a9dc3abb32238b053aeb3d823c30afdacbd/"
     "flux-2-klein-4b-Q4_0.gguf", "d1023499ef3f2f82ff7c50e6778495195c1b6cc34835741778868428111f9ff4", 2460378560),
    ("words.gguf", "https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/22c9fc8a8c7700b76a1789366280a6a5a1ad1120/"
     "Qwen3-4B-Q4_K_M.gguf", "f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a", 2497281312),
    ("colors.safetensors", "https://huggingface.co/black-forest-labs/FLUX.2-small-decoder/resolve/"
     "a3efc24f613ef42d9428af62fdbd6f5fd8856c4a/full_encoder_small_decoder.safetensors",
     "ea4273f02d1fafbf8e1d1c2cf6018ed8748652eb0bf34f2dd91171f16f15ab62", 249519092)]}

# For training; see training.py. PyTorch's own shop has the Windows version that can use an NVIDIA card.
ADDONS["training"] = {"about": "training tools, 2 to 3 GB", "minutes": 180, "files": {}, "packages": [
    "--extra-index-url", "https://download.pytorch.org/whl/cu132", "torch==2.15.0+cu132", "transformers==5.27.1",
    "peft==0.22.0", "accelerate==1.16.0", "bitsandbytes==0.51.0"]}
ADDONS["converter"] = {"about": "llama.cpp converter, 45 MB", "packages": [], "files": {}, "zip": (
    "https://github.com/ggml-org/llama.cpp/archive/22089e2be17c78565b3a63f3d3a2285ff008f83e.zip",
    "62582f5956cfa18e5d361a44bf00f7ed2c032ec492af0e032c42c9789df27a50"),
    "only": ("conversion/", "gguf-py/gguf/", "convert_hf_to_gguf.py", "LICENSE")}


def _qwen(size, version, *files):
    """The full version of a model that Ollama has in a compressed form. Only the full one can be trained."""
    return {"about": f"full Qwen 3.5 {size} model", "packages": [], "files": {}, "large": [
        (name, f"https://huggingface.co/Qwen/Qwen3.5-{size}/resolve/{version}/{name}", digest, length)
        for name, digest, length in (*files, *QWEN)]}


QWEN = [("chat_template.jinja", "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715", 7756),
        ("tokenizer_config.json", "316230d6a809701f4db5ea8f8fc862bc3a6f3229c937c174e674ff3ca0a64ac8", 16710),
        ("tokenizer.json", "5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42", 12807982),
        ("preprocessor_config.json", "27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516", 390),
        ("LICENSE", "bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a", 11544)]
ADDONS["train-4b"] = _qwen(
    "4B", "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a",
    ("config.json", "ddc63e1c717afa86c865bb5e01313d89d72bb53b97ad4a8a03ba8510c0621670", 3161),
    ("model.safetensors.index.json", "cf3f798ee02ba45f9622aa8892a47369ab667d0afbf154ee7c2212de42e6302d", 76196),
    ("model.safetensors-00001-of-00002.safetensors", "26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61", 5329398688),
    ("model.safetensors-00002-of-00002.safetensors", "cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188", 3990429408))
ADDONS["train-9b"] = _qwen(
    "9B", "c202236235762e1c871ad0ccb60c8ee5ba337b9a",
    ("config.json", "d0883072e01861ed0b2d47be3c16c36a8e81c224c7ffaa310c6558fb3f932b05", 3126),
    ("model.safetensors.index.json", "26d3539b516be613f39563617cb9d33b3f83d401298125be392c80cefb8f7fe5", 79657),
    ("model.safetensors-00001-of-00004.safetensors", "db6f444b43d318c92f360a13a25561a6a65b10c0631b8ed305a426dbaa6c380e", 5276436216),
    ("model.safetensors-00002-of-00004.safetensors", "31c7d7e2dd5d207840b31cc59083c8f4c4718959149e0358c0364052bb9a0330", 5335161512),
    ("model.safetensors-00003-of-00004.safetensors", "7ec36ba3a4176a44c3c0876ad80c56a2f70c84bf008d82e9501df642f17dadec", 5368717440),
    ("model.safetensors-00004-of-00004.safetensors", "b62b0c4cd7e44edee103ee8f4fe225f246d5e768e07bfd5f25b63a8aa1fdd0c6", 3325995712))


class AddonError(Exception):
    pass


def run(argv, stopping, timeout=600, folder=None, both=False, watched=True, leash=False, env=None):
    """Run a program to its end, or until the user presses Stop. Returns what it printed,
    or with `both` also its messages. One that is not `watched` may use a lot of memory.
    One on a `leash` can tell when Spedicus itself is gone."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as problems:
        process = subprocess.Popen([str(a) for a in argv], stdin=subprocess.PIPE if leash else subprocess.DEVNULL, stdout=out, stderr=out if both else problems, cwd=folder, env=env,
                                   creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
        if watched:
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
        if leash:
            process.stdin.close()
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


def _download_large(address, target, expected, size, stopping, tell):
    """Fetch a file of several GB. What has arrived stays, for the next try."""
    part, last = target.with_name(target.name + ".part"), -1
    for attempt in range(6):
        have = part.stat().st_size if part.exists() else 0
        if have >= size:
            break
        try:
            request = urllib.request.Request(address, headers={"Range": f"bytes={have}-"} if have else {})
            with urllib.request.urlopen(request, timeout=60) as source, open(
                    part, "ab" if source.status == 206 else "wb") as out:
                have = out.tell()
                while piece := source.read(1 << 20):
                    if stopping.is_set():
                        raise AddonError("Stopped by the user. What has arrived is kept.")
                    out.write(piece)
                    have += len(piece)
                    if (tenth := have * 10 // size) != last:
                        last = tenth
                        tell(f"Downloading: {have / 1e9:.1f} of {size / 1e9:.1f} GB.")
        except (OSError, http.client.HTTPException) as exc:
            if attempt == 5 or isinstance(exc, urllib.error.HTTPError) and exc.code < 500 and exc.code != 429:
                raise AddonError(f"{exc}. What has arrived is kept, so ask again to carry on.") from exc
            stopping.wait(2 ** attempt)
    digest = hashlib.sha256()
    with open(part, "rb") as file:
        while piece := file.read(1 << 22):
            digest.update(piece)
    if digest.hexdigest() != expected:
        part.unlink()
        raise AddonError(f"{target.name} did not arrive as expected, so it was thrown away. Try again.")
    part.replace(target)


def _get_large(folder, wanted, stopping, tell):
    draft = folder.with_name(folder.name + ".part")
    draft.mkdir(parents=True, exist_ok=True)
    missing = [f for f in wanted["large"] if not (draft / f[0]).exists()]
    need = sum(f[3] for f in missing) - sum(p.stat().st_size for p in draft.glob("*.part"))
    free = shutil.disk_usage(draft).free
    if free < need + 2_000_000_000:
        raise AddonError(f"The {wanted['about']} needs {need / 1e9 + 2:.0f} GB of free disk space, and there is {free / 1e9:.0f} GB.")
    tell(f"Downloading the {wanted['about']}, {need / 1e9:.1f} GB. This happens once and can take a while.")
    for name, address, digest, size in missing:
        _download_large(address, draft / name, digest, size, stopping, tell)
    _settle(draft, folder)
    return folder


def get(home, name, stopping, online=True, tell=lambda text: None):
    """Return the folder of an addon, installing it first if it is not there."""
    wanted, base = ADDONS[name], Path(home) / "addons"
    # The versions are in the name, so an update installs afresh.
    stamp = hashlib.sha256(repr((wanted["packages"], wanted["files"], sys.version_info[:2]) if wanted["packages"] else
                                (wanted.get("zip"), wanted.get("large"))).encode()).hexdigest()[:8]
    folder = base / f"{name}-{stamp}"
    if folder.exists():
        return folder
    if not online:
        raise AddonError(f"This needs the {wanted['about']}, which is not installed, and Spedicus is offline.")
    if "zip" in wanted and not wanted["zip"]:
        raise AddonError(f"There is no {wanted['about']} for this kind of computer yet.")
    if "large" in wanted:
        try:
            return _get_large(folder, wanted, stopping, tell)
        except OSError as exc:
            raise AddonError(f"Could not install the {wanted['about']}: {exc}") from exc
    tell(f"Installing the {wanted['about']}. This happens once.")
    base.mkdir(parents=True, exist_ok=True)
    draft = Path(tempfile.mkdtemp(prefix="new-", dir=base))
    try:
        if wanted["packages"]:
            run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-warn-script-location",
                 "--only-binary", ":all:", "--target", draft, *wanted["packages"]], stopping, wanted.get("minutes", 20) * 60)
        for file, digest in wanted["files"].items():
            _download(VOICES + file, draft / file, digest, stopping)
        if "zip" in wanted:
            _download(wanted["zip"][0], draft / "it.zip", wanted["zip"][1], stopping)
            with zipfile.ZipFile(draft / "it.zip") as packed:
                only = wanted.get("only", "")  # Of a source archive, which has one folder with everything in it.
                packed.extractall(draft, [n for n in packed.namelist() if not only or n.partition("/")[2].startswith(only)])
            (draft / "it.zip").unlink()
            for file in draft.iterdir():
                file.chmod(0o755)
        _settle(draft, folder)
    except (OSError, zipfile.BadZipFile, AddonError) as exc:
        raise AddonError(f"Could not install the {wanted['about']}: {exc}") from exc
    finally:
        shutil.rmtree(draft, ignore_errors=True)
    return folder


def work(folder, worker, *args, stopping, timeout=600):
    """Run one of the *_worker.py programs with an addon available to it."""
    return run([sys.executable, "-X", "utf8", Path(__file__).with_name(f"{worker}_worker.py"), folder, *args],
               stopping, timeout)
