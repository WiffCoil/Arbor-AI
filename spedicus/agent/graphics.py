"""The graphics card: which one there is, whether Spedicus thinks on it and if not why, and how
much of it Spedicus may use. Everything is looked up on this computer, and nothing is sent anywhere.
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from .llm import ModelError
from .transfers import Transfer

BIG, SMALL = "qwen3.5:9b", "qwen3.5:4b"
NEEDS = {BIG: 8, SMALL: 5}  # GB on the card, with the picture part and room to work. Rounded up.
DOWNLOAD = {BIG: 6.6, SMALL: 3.4}  # GB
ROOMY = 9  # GB. On a smaller card the big model would spill over onto the processor, which is several times slower.
# For each choice: whether it may be the big model, how much it can hold at once (tokens), and
# for how many minutes after an answer it stays on the card.
LEVELS = {"light": (False, 16384, 5), "normal": (True, 16384, 15), "all": (True, 32768, 60)}
WINDOWS = sys.platform == "win32"
# What the settings of Windows call a display adapter.
ADAPTERS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
BRANDS = {"ven_10de": "NVIDIA", "ven_1002": "AMD", "ven_8086": "Intel"}
OLD_NVIDIA, NEW_OLLAMA = 551, (0, 30)  # Ollama's docs/windows.mdx; before 0.30 Vulkan (AMD, Intel) was off by itself.
HIDERS = ("CUDA_VISIBLE_DEVICES", "GGML_VK_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES", "OLLAMA_LLM_LIBRARY")


def _number(text):
    try:
        return float(text)
    except ValueError:  # Such as "[N/A]".
        return None


def _nvidia_tools():
    """Where NVIDIA's own tool can be. Old drivers do not put it on the path, and a 32-bit
    Python does not see the real System32 unless it asks for Sysnative."""
    windows, programs = (os.environ.get(k) or d for k, d in (("SystemRoot", r"C:\Windows"), ("ProgramW6432", r"C:\Program Files")))
    places = [shutil.which("nvidia-smi")]
    if WINDOWS:
        places += [f"{windows}\\System32\\nvidia-smi.exe", f"{windows}\\Sysnative\\nvidia-smi.exe",
                   f"{programs}\\NVIDIA Corporation\\NVSMI\\nvidia-smi.exe"]
    return [p for p in dict.fromkeys(places) if p and os.path.isfile(p)]


def nvidia(timeout=10):
    """(NVIDIA's cards, what went wrong). Memory is in GB, and None if the tool does not say."""
    trouble = ""
    for tool in _nvidia_tools():
        try:
            done = subprocess.run([tool, "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"],
                                  capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
        except subprocess.TimeoutExpired:
            return [], f"NVIDIA's tool nvidia-smi did not answer in {timeout} seconds."
        except (OSError, subprocess.SubprocessError) as exc:
            trouble = f"NVIDIA's tool nvidia-smi did not start: {exc}."
            continue
        found = []
        for line in done.stdout.splitlines():
            if len(parts := [p.strip() for p in line.rsplit(",", 3)]) == 4:
                total, free = _number(parts[1]), _number(parts[2])
                found.append({"name": parts[0], "brand": "NVIDIA", "memory": total and total / 1024,
                              "free": None if free is None else free / 1024, "driver": parts[3]})
        if found:
            return found, ""
        trouble = "NVIDIA's tool nvidia-smi found no card. It said: " + " ".join((done.stdout + done.stderr).split())[:200]
    return [], trouble


def registered():
    """The cards in the settings of Windows, of every brand. Quick, and it cannot hang. The memory that
    Windows reports elsewhere (AdapterRAM) stops at 4 GB; this one does not."""
    try:
        import winreg
    except ImportError:
        return []
    found = []

    def value(key, name):
        try:
            return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ADAPTERS) as adapters:
            for n in range(64):
                try:
                    with winreg.OpenKey(adapters, f"{n:04}") as key:
                        device, memory = str(value(key, "MatchingDeviceId")).lower(), value(key, "HardwareInformation.qwMemorySize")
                        brand = next((b for sign, b in BRANDS.items() if sign in device), "")
                        if not brand:  # Remote desktops, virtual screens.
                            continue
                        if isinstance(memory, bytes):
                            memory = int.from_bytes(memory, "little")
                        driver = str(value(key, "DriverVersion") or "")
                        if brand == "NVIDIA" and len(digits := driver.replace(".", "")[-5:]) == 5:  # 32.0.15.6614 is 566.14.
                            driver = f"{digits[:3]}.{digits[3:]}"
                        found.append({"name": str(value(key, "DriverDesc") or f"{brand} graphics"), "brand": brand,
                                      "memory": memory / 2 ** 30 if memory else None, "free": None, "driver": driver})
                except OSError:
                    continue
    except OSError:
        pass
    return found


def cards():
    """(every graphics card that was found, the one with the most memory first; what went wrong)."""
    asked, trouble = nvidia()
    known = registered()
    for card in asked:
        card["memory"] = card["memory"] or next((k["memory"] for k in known if k["name"] == card["name"]), None)
    found = asked + [k for k in known if not (asked and k["brand"] == "NVIDIA")]
    if trouble and known and not any(k["brand"] == "NVIDIA" for k in known):
        trouble = ""  # The tool of a card that is no longer there.
    return sorted(found, key=lambda c: -(c["memory"] or 0)), trouble


def ollama_folder():
    """Where Ollama is, also if it was installed a moment ago and is not on the path yet. Or None."""
    installed = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
    program = shutil.which("ollama") or (str(installed) if installed.is_file() else None)
    return Path(program).parent if program else None


def ollama_saw(home):
    """What Ollama wrote down when it looked for graphics cards: (their names or None if unknown, warnings)."""
    logs = [Path(os.environ.get("LOCALAPPDATA") or home) / "Ollama/server.log", Path(home) / "ollama.log"]
    names, warnings = None, []
    try:
        for log in sorted((p for p in logs if p.is_file()), key=lambda p: -p.stat().st_mtime):
            with open(log, encoding="utf-8", errors="replace") as lines:
                for line in lines:
                    if "discovering available GPUs" in line:  # It was started again.
                        names, warnings = None, []
                    elif 'msg="inference compute"' in line:
                        names = names or []
                        if "library=cpu" not in line and (m := re.search(r'description="?([^"=]+?)"?(?: \w+=|$)', line)):
                            names.append(m[1])
                    elif "level=WARN" in line and re.search(r"driver (is )?too old|user overrode visible", line):
                        warnings.append(line)
            if names is not None:  # Else this one did not get far, because the other was running already.
                break
    except OSError:
        pass
    return names, warnings


class Graphics:
    """How much of the graphics card Spedicus may use, and how it is going."""

    def __init__(self, llm, home, model=None, context=None):
        self.llm, self.home, self.path = llm, Path(home), Path(home) / "graphics.json"
        self.own = copy.copy(llm)  # For questions meanwhile: Stop closes the connection of the other one.
        self.model, self.context = model, context  # What the owner asked for at the start goes first.
        self.level, self.doing, self.problem, self.note = "light", "", "", ""
        self.lock = threading.Lock()
        try:
            level = json.loads(self.path.read_text(encoding="utf-8"))["level"]
            self.level = level if level in LEVELS else "light"
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.cards, self.trouble = cards()
        llm.before = self.choose

    def wanted(self, level=None):
        big = LEVELS[level or self.level][0] and self.cards and (self.cards[0]["memory"] or 0) > ROOMY
        return self.model or (BIG if big else SMALL)

    def _loaded(self):
        return self.own.loaded() if hasattr(self.own, "loaded") else {}

    def _has(self, model):
        try:
            return self.own.installed(model)
        except ModelError:
            return False

    def room(self):
        """GB on the card that other programs leave for Spedicus, or None if that is not known."""
        if not (self.cards and self.cards[0]["free"] is not None):
            return None
        now, _ = nvidia(5)
        free = next((c["free"] for c in now if c["name"] == self.cards[0]["name"]), None)
        ours = sum(vram for name, (_, vram) in self._loaded().items() if name in {BIG, SMALL, self.llm.model})
        return None if free is None else free + ours / 2 ** 30

    def choose(self):
        """Just before a model is loaded: which one, how large, and for how long. A game that is open goes first."""
        model, room, self.note = self.wanted(), self.room(), ""
        _, context, minutes = LEVELS[self.level]
        big_fits = bool(self.cards) and (self.cards[0]["memory"] or 0) > ROOMY
        if not self.model and big_fits and not self._has(model):
            other = SMALL if model == BIG else BIG
            if self._has(other):  # Several GB are never fetched without asking.
                self.note = (f"The model for this choice, {model}, is not downloaded, so Spedicus uses {other}. "
                             "Choose it again in Settings to download it.")
                model = other
        if room is not None and room < NEEDS.get(model, 0):
            if model == BIG and not self.model and self._has(SMALL):
                self.note = f"Other programs leave {room:.0f} GB of the card free, so Spedicus uses its small model for now."
                model = SMALL
            if room < NEEDS[model]:
                self.note = (f"Other programs, such as a game, leave only {room:.1f} GB of the card free and Spedicus needs about "
                             f"{NEEDS[model]}, so part of it runs on the processor, which is slow. Close them for quick answers.")
        for name in self._loaded():
            if name in {BIG, SMALL} - {model}:  # It would push this one off the card.
                self.own.unload(name)
        self.llm.model, self.llm.context, self.llm.keep = model, self.context or context, minutes

    def set(self, level, desk, download=False):
        """The owner's choice. Returns the GB to download if that has to be agreed to first."""
        if level not in LEVELS:
            raise ValueError("That is not one of the choices.")
        model = self.wanted(level)
        if not self._has(model) and model in DOWNLOAD:
            if not download:
                return DOWNLOAD[model]
            with self.lock:
                if self.doing:
                    raise ValueError("Spedicus is already downloading a model.")
                self.doing, self.problem = f"Downloading {model}…", ""
            threading.Thread(target=self._fetch, args=(level, model, desk), daemon=True).start()
            return 0
        self._use(level, desk)
        return 0

    def _use(self, level, desk):
        self.level = level
        self.path.write_text(json.dumps({"level": level}), encoding="utf-8")
        self.llm.until = 0  # Also if it is busy: then this counts from the next question.
        if desk.take():
            try:
                self.choose()
            finally:
                desk.leave()

    def _fetch(self, level, model, desk):
        try:
            with Transfer("Model that Spedicus thinks with", model) as shown:
                parts = {}  # A model comes in several files.
                for item in self.own.pull(model):
                    if not item.get("total"):
                        continue
                    parts[item.get("digest")] = item.get("completed", 0), item["total"]
                    shown.at(*(sum(n) for n in zip(*parts.values())))
                    self.doing = f"Downloading {model}: {item.get('completed', 0) / 1e9:.1f} of {item['total'] / 1e9:.1f} GB"
            self._use(level, desk)
        except (ModelError, OSError) as exc:
            self.problem = f"The download did not work: {exc}. Choose it again to go on where it stopped."
        finally:
            self.doing = ""

    def free(self, desk):
        """Give the memory back now."""
        if not desk.take():
            raise ValueError("Spedicus is still working. Stop it first.")
        try:
            for name in self._loaded():
                if name in {BIG, SMALL, self.llm.model, f"{self.llm.model}:latest"}:
                    self.own.unload(name)
            self.llm.until = 0
        finally:
            desk.leave()

    def _why(self, held, partly):
        """Why the model is not on the card, and the one thing to do about it."""
        hidden = [n for n in HIDERS if os.environ.get(n)] + (["OLLAMA_VULKAN"] if os.environ.get("OLLAMA_VULKAN") == "0" else [])
        saw, warnings = ollama_saw(self.home)
        if not self.cards:
            return ("Spedicus found no graphics card that it knows." + (f" {self.trouble}" if self.trouble else ""),
                    "If there is one, install its newest driver from nvidia.com, amd.com or intel.com and restart the PC.")
        card, version = self.cards[0], self.own.version() if hasattr(self.own, "version") else ""
        numbers = tuple(int(n) for n in re.findall(r"\d+", version)[:2])
        driver = _number(".".join(card["driver"].split(".")[:2])) if card["driver"] else None
        if partly:  # Then the driver and Ollama are fine.
            return self._crowded(held)
        if hidden or any("user overrode" in w for w in warnings):
            return (f"A setting of Windows hides the card from Ollama{': ' + ', '.join(hidden) if hidden else ''}.",
                    "Remove it under \"Edit environment variables for your account\" in the Start menu, and restart the PC.")
        if card["brand"] == "NVIDIA" and driver and driver < OLD_NVIDIA or any("too old" in w for w in warnings):
            return (f"The driver of the card is too old for Ollama{' (' + card['driver'] + ')' if card['driver'] else ''}.",
                    "Install the newest driver with the NVIDIA app or from nvidia.com/drivers, and restart the PC."
                    if card["brand"] == "NVIDIA" else f"Install the newest driver from {card['brand'].lower()}.com, and restart the PC.")
        if card["brand"] != "NVIDIA" and numbers and numbers < NEW_OLLAMA:
            return f"Ollama {version} is too old for this card.", "Install the newest one from ollama.com/download, and start Spedicus again."
        folder = ollama_folder()
        if WINDOWS and card["brand"] == "NVIDIA" and folder and (folder / "lib/ollama").is_dir() and not list((folder / "lib/ollama").glob("cuda_v*")):
            return "Ollama is installed without its part for NVIDIA cards.", "Install it again from ollama.com/download, and restart the PC."
        if saw == []:
            if card["brand"] == "Intel" or (card["memory"] or 9) < 2:
                return ("Ollama does not use graphics that are built into the processor.",
                        "Nothing is broken: Spedicus works on the processor, only slower.")
            return ("Ollama saw no card when it started. This happens when it was started before the driver was ready, or after sleep.",
                    "Restart the PC and start Spedicus again. If this stays, install Ollama again from ollama.com/download.")
        return self._crowded(held)

    def _crowded(self, held):
        card = self.cards[0]
        if card["memory"] and card["memory"] * 0.9 < held:
            return ("The card is too small for this model.", f"Choose Light in Settings, or start with a smaller model: Spedicus.cmd --model {SMALL[:-2]}2b")
        room = self.room()
        if room is not None and room < NEEDS.get(self.llm.model, held):
            return f"Other programs leave only {room:.1f} GB of the card free.", "Close games and other heavy programs, and start Spedicus again."
        return ("Ollama did not put it there, and does not say why.",
                "Restart the PC and start Spedicus again. If this stays, install Ollama again from ollama.com/download.")

    def status(self):
        """For the page and the start window, in plain words."""
        held = next((v for k, v in self._loaded().items() if k in (self.llm.model, f"{self.llm.model}:latest")), None)
        text, good, name = [], None, self.cards[0]["name"] if self.cards else "your graphics card"
        for card in self.cards:
            text.append(", ".join(filter(None, [card["name"], card["memory"] and f"{card['memory']:.0f} GB", card["driver"] and f"driver {card['driver']}"])))
        lines = ["Graphics card: " + ("; ".join(text) or "none found") + "."]
        if not held:
            lines.append("Spedicus is not using it now. The model loads again with your next message.")
        else:
            size, vram = (b / 2 ** 30 for b in held)
            share = vram / size if size else 0
            good = share >= 0.99
            if good:
                lines.append(f"Spedicus thinks on {name} and uses at least {vram:.1f} GB of its memory.")
            elif self.cards and share > 0.01:
                lines.append(f"Only {share:.0%} of the model is on {name} (about {vram:.1f} GB). The rest runs on the processor, which is slow.")
            else:
                lines.append("Spedicus thinks on the processor, not on a graphics card. That is slow.")
            if not good and "Other programs" not in self.note:
                lines += self._why(size, bool(self.cards) and share > 0.01)
                lines += [self.trouble] if self.trouble and self.trouble not in lines[-2] else []
        return {"text": lines + ([self.note] if self.note else []), "good": good, "level": self.level, "doing": self.doing, "problem": self.problem,
                "fixed": self.model or "", "model": self.llm.model, "minutes": LEVELS[self.level][2]}
