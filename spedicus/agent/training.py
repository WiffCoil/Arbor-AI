"""Training the model itself, on answers that somebody checked: level 3 of docs/LEARNING.md.

A small add-on is trained on the graphics card and put into a copy of the model. The copy gets a
name of its own in Ollama and takes the same tests as the old one. The old model is never changed.
The heavy work is done by train_worker.py, in a program of its own with its own packages.
"""
import atexit
import datetime
import functools
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

from . import addons
from .llm import ModelError, Ollama

ROOT = Path(__file__).resolve().parents[2]
# Which full model belongs to a model in Ollama, and GB of memory: of the card, and free when training starts.
BASES = {"qwen3.5:4b": {"addon": "train-4b", "card": 7.5, "free": 6},
         "qwen3.5:9b": {"addon": "train-9b", "card": 11.5, "free": 10}}
SETTINGS = {"group": 4, "rounds": 3, "rate": 1e-4, "rank": 16, "longest": 4096}
TOOLS_SPACE = 12e9  # Bytes on the disk that the training tools need, with room to unpack them.
ASKED = 20  # Held-out questions that both models answer.
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if addons.WINDOWS else {}


class TrainingError(Exception):
    """Something the owner should read."""


@functools.cache
def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _lines(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.readlines()
    except FileNotFoundError:
        return []


def _lessons(lines):
    """What the teacher asked and somebody or something other than a model checked."""
    for line in lines:
        try:
            lesson = json.loads(line)
            messages = [{"role": m["role"], "content": m["content"]} for m in lesson["messages"]]
            if lesson["checked_by"] in ("code", "source") and messages[0]["role"] == "user" and \
                    messages[-1]["role"] == "assistant" and all(isinstance(m["content"], str) and m["content"].strip() for m in messages):
                yield {"messages": messages}
        except (ValueError, KeyError, IndexError, TypeError):
            continue


def gather(home):
    """The examples to learn from, the ones held out, and how many came from the owner and from lessons.
    One in ten is held out, chosen by its first question, so it stays held out when there are more."""
    found = {}
    lessons = list(_lessons(_lines(Path(home) / "lessons.jsonl")))
    good = list(_script("export_training").examples(_lines(Path(home) / "feedback.jsonl")))
    for source, examples in (("lessons", lessons), ("good", good)):  # The owner has the last word.
        for example in examples:
            messages = example["messages"]
            if "<|im_" in json.dumps(messages):  # The marks between messages must not be in them.
                continue
            last = max(i for i, m in enumerate(messages) if m["role"] == "user")
            found[" ".join(json.dumps(messages[:last + 1], sort_keys=True).lower().split())] = (source, messages)
    learn, held = [], []
    for source, messages in found.values():
        first = " ".join(messages[0]["content"].lower().split())
        (held if int(hashlib.sha256(first.encode()).hexdigest(), 16) % 10 == 0 else learn).append(messages)
    count = Counter(source for source, _ in found.values())
    return learn, held, count["good"], count["lessons"]


def card():
    """The NVIDIA card with the most memory, or None."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version,compute_cap",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15,
                             check=True, **HIDDEN).stdout
        cards = []
        for line in out.splitlines():
            name, total, free, driver, kind = (part.strip() for part in line.rsplit(",", 4))
            cards.append({"name": name, "total": float(total) / 1024, "free": float(free) / 1024,
                          "driver": int(driver.split(".")[0]), "kind": float(kind)})
        return max(cards, key=lambda c: c["total"], default=None)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def ollama_program(name="ollama"):
    """Ollama itself, or one of the programs that come with it."""
    installed = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
    ollama = shutil.which("ollama") or (str(installed) if installed.is_file() else None)
    if name == "ollama" or not ollama:
        return ollama
    folder = Path(ollama).resolve().parent
    for place in (folder / "lib/ollama", folder.parent / "lib/ollama", folder):
        for file in (place / f"{name}.exe", place / name):
            if file.is_file():
                return str(file)


def _read(path, otherwise):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return otherwise


def chosen(home, base):
    """The model to start with: `base`, or the trained one that the owner chose in its place."""
    name = _read(Path(home) / "training.json", {}).get("using", {}).get(base)
    try:
        if name and not Ollama(name).installed():
            return base  # It was deleted.
    except ModelError:
        pass  # Ollama is not running yet, so take its word for it.
    return name or base


def closeness(said, good):
    """How many words two answers share, from 0 to 1. Rough, but the same for both models."""
    said, good = (Counter(re.findall(r"\w+", text.lower())) for text in (said, good))
    shared = sum((said & good).values())
    return 2 * shared / max(1, sum(said.values()) + sum(good.values()))


def _written(message):
    calls = [[c["function"]["name"], c["function"].get("arguments")] for c in message.get("tool_calls") or []]
    return (message.get("content") or "") + (json.dumps(calls, ensure_ascii=False) if calls else "")


class Training:
    """`agent` lends its model and instructions. `desk` keeps the chat waiting meanwhile."""
    def __init__(self, agent, desk, home, tell=None):
        self.agent, self.desk, self.home = agent, desk, Path(home)
        self.now, self.notes = self.home / "training", self.home / "training.json"
        self.stopping, self.thread, self.tell = threading.Event(), None, tell
        self.stage, self.error, self.begun, self.known = "", "", None, None
        self.lock = threading.Lock()

    # What there is

    def base(self):
        """The model from Ollama that the one in use was made from, or None if it cannot be trained."""
        name = self.agent.llm.model
        for made in self._notes()["models"]:
            if made["name"] == name:
                return made["base"]
        return name if name in BASES else None

    def _notes(self):
        return {"models": [], "using": {}, **_read(self.notes, {})}

    def _write(self, notes):
        draft = self.notes.with_suffix(".tmp")
        draft.write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
        draft.replace(self.notes)

    def _installed(self, name):
        return any((self.home / "addons").glob(f"{name}-????????"))

    def _sizes(self, base):
        """Bytes still to download, and bytes needed on the disk."""
        full = sum(file[3] for file in addons.ADDONS[BASES[base]["addon"]]["large"])
        tools, model = self._installed("training"), self._installed(BASES[base]["addon"])
        return ((0 if tools else 3e9) + (0 if model else full),
                (0 if tools else TOOLS_SPACE) + (0 if model else full) + 1.65 * full + 2e9)

    def missing(self, examples=None, anyway=False):
        """What stands in the way of training on this computer, in plain words."""
        base, found = self.base(), []
        if not base:
            return [f"Only {' and '.join(BASES)} can be trained, and models made from them. You use {self.agent.llm.model}."]
        need = BASES[base]
        if self.known is None:
            self.known = (card(),)
        graphics = self.known[0]
        if not graphics:
            found.append("An NVIDIA graphics card. None was found, and on the processor it would take weeks.")
        elif graphics["kind"] < 7.5:
            found.append(f"A newer graphics card. The training tools need an NVIDIA RTX, or a GTX 16. Yours is a {graphics['name']}.")
        elif graphics["total"] < need["card"]:
            found.append(f"More memory on the graphics card. Training {base} needs {need['card'] + .5:.0f} GB, and yours has "
                         f"{graphics['total']:.0f} GB." + (" The smaller model would fit. To use and train that one, start "
                         "Spedicus with: python Spedicus.py --model qwen3.5:4b"
                                                           if base != "qwen3.5:4b" and graphics["total"] >= 7.5 else ""))
        elif graphics["driver"] < 580:
            found.append(f"A newer NVIDIA driver: version 580 or later. Yours is {graphics['driver']}.")
        if not (3, 11) <= sys.version_info[:2] <= (3, 14) or platform.machine().lower() not in ("amd64", "x86_64"):
            found.append("Python 3.11 to 3.14, the 64-bit kind for Intel and AMD. "
                         f"Yours is {platform.python_version()} for {platform.machine()}.")
        if not ollama_program("llama-quantize"):
            found.append("A newer Ollama. The one on this PC has no program to compress a model. Get it from ollama.com/download.")
        space, free = self._sizes(base)[1], shutil.disk_usage(self.home).free
        if free < space and not self._paused():
            found.append(f"{space / 1e9:.0f} GB of free disk space. There is {free / 1e9:.0f} GB.")
        examples = sum(gather(self.home)[2:]) if examples is None else examples
        enough = _script("export_training").ENOUGH
        if examples < enough and not anyway:
            found.append(f"{enough - examples} more good examples. There are {examples}, and with fewer than {enough} "
                         "training usually makes a model worse.")
        return found

    def _paused(self):
        return (self.now / "job.json").exists()

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def view(self):
        good, lessons = gather(self.home)[2:]
        base, notes, progress = self.base(), self._notes(), _read(self.now / "progress.json", {})
        running, part, left = self.running(), None, None
        if running and self.stage.startswith("Learning") and progress.get("steps"):
            part = progress["step"] / progress["steps"]
            if self.begun is None:
                self.begun = (time.monotonic(), progress["step"])
            done = progress["step"] - self.begun[1]
            if done > 2:
                left = round((time.monotonic() - self.begun[0]) / done * (progress["steps"] - progress["step"]) / 60)
        return {"good": good, "lessons": lessons, "enough": _script("export_training").ENOUGH, "base": base,
                "model": self.agent.llm.model, "missing": [] if running else self.missing(good + lessons),
                "download": round(self._sizes(base)[0] / 1e9) if base else 0, "running": running,
                "paused": not running and self._paused(), "stage": self.stage if running else "", "part": part,
                "minutes": left, "error": self.error, "last": (notes["models"] or [None])[-1]}

    # Doing it

    def start(self, anyway=False):
        with self.lock:
            if self.running():
                raise TrainingError("It is already training.")
            self.known = None
            if self.agent.toolbox.private:
                raise TrainingError("Close the private chat first.")
            if missing := self.missing(anyway=anyway):
                raise TrainingError("Training cannot start yet. Still needed: " + " ".join(missing))
            if not self.desk.take():
                raise TrainingError("Spedicus is still working. Train when it is done.")
            self.stopping.clear()
            self.stage, self.error, self.begun = "Getting ready.", "", None
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        atexit.register(self.stop)

    def stop(self):
        """What it has learned so far is kept for the next time."""
        self.stopping.set()
        if self.running():
            self.thread.join(20)

    def _say(self, text):
        self.stage = text
        if self.tell:
            self.tell(text)

    def _run(self):
        def hold():  # Its world and its teacher leave the model alone while the owner is said to be using it.
            while not over.wait(5):
                self.desk.used = time.monotonic()
        over = threading.Event()
        threading.Thread(target=hold, daemon=True).start()
        try:
            self._train()
        except (TrainingError, addons.AddonError, ModelError, OSError) as exc:
            self.error = "Stopped. What it has learned so far is kept. Start again to carry on." if self.stopping.is_set() else str(exc)
        except Exception as exc:  # Whatever it is, the chat has to work again.
            self.error = f"Training broke off: {type(exc).__name__}: {exc}"
        finally:
            over.set()
            self.desk.leave()
            if self.tell and self.error:
                self.tell(self.error)

    def _prepare(self, base):
        """Write down what to learn, unless there is something to carry on with."""
        job = _read(self.now / "job.json", {})
        if job.get("model") == base:
            return job
        shutil.rmtree(self.now, ignore_errors=True)
        self.now.mkdir(parents=True)
        system = self.agent._system()
        learn, held = gather(self.home)[:2]
        for name, examples in (("examples", learn), ("held", held)):
            with open(self.now / f"{name}.jsonl", "w", encoding="utf-8") as file:
                for messages in examples:
                    example = {"messages": [system, *messages]}
                    if any(m.get("tool_calls") for m in messages):  # The list is long, so only where it matters.
                        example["tools"] = self.agent.toolbox.specs
                    file.write(json.dumps(example, ensure_ascii=False) + "\n")
        job = {**SETTINGS, "model": base, "count": len(learn)}
        self._job(job)
        return job

    def _job(self, job):
        draft = self.now / "job.tmp"
        draft.write_text(json.dumps(job), encoding="utf-8")
        draft.replace(self.now / "job.json")

    def _worker(self, tools, what):
        addons.run([sys.executable, "-X", "utf8", Path(__file__).with_name("train_worker.py"), tools, what,
                    self.now / "job.json"], self.stopping, 7 * 86400, watched=False, leash=True)

    def _train(self):
        base, llm = self.base(), self.agent.llm
        job = self._prepare(base)
        tools = addons.get(self.home, "training", self.stopping, tell=self._say)
        converter = addons.get(self.home, "converter", self.stopping, tell=self._say)
        full = addons.get(self.home, BASES[base]["addon"], self.stopping, tell=self._say)
        about = next(iter(llm._stream("POST", "/api/show", {"model": base}, timeout=15)))
        inside = next(p.parent for p in converter.rglob("convert_hf_to_gguf.py"))
        job.update(base=str(full), converter=str(inside), eyes="vision" in about.get("capabilities", []))
        self._job(job)

        self._say("Learning from the examples.")
        for name in {llm.model, base}:
            llm.unload(name)
        self._room(BASES[base]["free"])
        self._worker(tools, "train")
        progress = _read(self.now / "progress.json", {})
        if not progress.get("better"):
            self._finish({"base": base, "name": None, "examples": job["count"], "offered": False,
                          "why": "It answered questions it had not seen worse after training than before, so nothing was changed. "
                                 "More examples, or more different ones, may help."})
            return

        self._say("Putting what it learned into a copy of the model.")
        self._worker(tools, "convert")
        small, level = self.now / "small.gguf", about.get("details", {}).get("quantization_level") or "Q4_K_M"
        self._say("Compressing the copy.")
        addons.run([ollama_program("llama-quantize"), self.now / "model.gguf", small, level], self.stopping, 7200,
                   both=True, watched=False)
        (self.now / "model.gguf").unlink()
        name = self._create(base, about["modelfile"], job["eyes"])
        try:
            self._compare(base, name, job, progress)
        except BaseException:
            self._delete(name)  # Not tested, so not offered. The training itself is kept.
            raise

    def _room(self, need):
        for _ in range(20):
            graphics = card()
            if not graphics or graphics["free"] >= need:
                return
            if self.stopping.wait(1):
                raise TrainingError("Stopped.")
        raise TrainingError(f"The graphics card has {graphics['free']:.1f} GB of free memory, and training needs {need} GB. "
                            "Close games, browsers and other programs that use it, and try again.")

    def _create(self, base, modelfile, eyes):
        """A new model in Ollama, with the same settings as the old one."""
        llm = self.agent.llm
        taken = {m["name"] for item in llm._stream("GET", "/api/tags", timeout=15) for m in item.get("models") or []}
        name = first = f"spedicus:{datetime.date.today()}"
        count = 1
        while name in taken:
            count += 1
            name = f"{first}-{count}"
        self._say(f"Adding the copy to Ollama as {name}.")
        kept = [line for line in modelfile.splitlines() if not re.match(r"(#|FROM |ADAPTER |DRAFT )", line)]
        files = ["small.gguf"] + (["eyes.gguf"] if eyes else [])
        (self.now / "Modelfile").write_text("\n".join([f"FROM ./{f}" for f in files] + kept) + "\n", encoding="utf-8")
        addons.run([ollama_program(), "create", name, "-f", "Modelfile"], self.stopping, 3600, self.now, both=True,
                   watched=False, env={**os.environ, "OLLAMA_HOST": f"{llm.host}:{llm.port}"})
        for file in files:
            (self.now / file).unlink()
        return name

    def _delete(self, name):
        try:
            for _ in self.agent.llm._stream("DELETE", "/api/delete", {"model": name}, timeout=60):
                pass
        except ModelError:
            pass

    def _exam(self, name):
        llm = self.agent.llm
        out = addons.run([sys.executable, "-X", "utf8", ROOT / "scripts/exam.py", "--model", name, "--repeat", 3,
                          "--ollama", f"http://{llm.host}:{llm.port}"], self.stopping, 6 * 3600, watched=False)
        passed = re.search(r": (\d+) of (\d+) passed", out)
        if not passed:
            raise TrainingError("The exam did not finish.")
        return [int(passed[1]), int(passed[2])]

    def _held(self, name):
        """How close it comes to the good answers that it was never trained on, from 0 to 100."""
        llm, scores = Ollama(name, f"http://{self.agent.llm.host}:{self.agent.llm.port}"), []
        for line in _lines(self.now / "held.jsonl")[:ASKED]:
            example = json.loads(line)
            messages = example["messages"]
            last = max(i for i, m in enumerate(messages) if m["role"] == "user")
            said = {"content": "", "tool_calls": []}
            for piece in llm.chat(messages[:last + 1], example.get("tools", []), False, limit=600, steady=True):
                if self.stopping.is_set():
                    raise TrainingError("Stopped.")
                said["content"] += piece.get("content") or ""
                said["tool_calls"] += piece.get("tool_calls") or []
            scores.append(closeness(_written(said), _written(messages[last + 1])))
        return round(100 * sum(scores) / len(scores), 1) if scores else 0

    def _compare(self, base, name, job, progress):
        results = {}
        for which, model in (("old", base), ("new", name)):
            self._say(f"Testing the {which} model: the exam. This takes a while.")
            exam = self._exam(model)
            self._say(f"Testing the {which} model: questions it was not trained on.")
            results[which] = {"exam": exam, "held": self._held(model)}
            self.agent.llm.unload(model)
        old, new = results["old"], results["new"]
        good = new["exam"][0] >= old["exam"][0] and new["held"] >= old["held"]
        if not good:
            self._delete(name)
        self._finish({"base": base, "name": name if good else None, "examples": job["count"], "offered": good, **results,
                      "surprise": progress.get("scores"), "why": "It did at least as well as the old model." if good else
                      "It did worse than the old model, so it was thrown away. You still have the old one."})

    def _finish(self, result):
        notes = self._notes()
        notes["models"].append({"date": f"{datetime.date.today()}", **result})
        self._write(notes)
        shutil.rmtree(self.now, ignore_errors=True)
        self._say(result["why"])

    def use(self, trained):
        """Switch to the newest trained model, or back to the old one. Remembered for the next start."""
        base, notes = self.base(), self._notes()
        made = [m for m in notes["models"] if m["base"] == base and m["offered"]]
        if self.running() or not base or trained and not made:
            raise TrainingError("There is no trained model to use." if not self.running() else "It is still training.")
        name = made[-1]["name"] if trained else base
        notes["using"][base] = name
        if not Ollama(name, f"http://{self.agent.llm.host}:{self.agent.llm.port}").installed():
            raise TrainingError(f"{name} is no longer in Ollama.")
        if not self.desk.take():
            raise TrainingError("Spedicus is still working. Try again when it is done.")
        try:
            self._write(notes)
            self.agent.llm.unload()
            self.agent.llm.model = name
        finally:
            self.desk.leave()
        return name
