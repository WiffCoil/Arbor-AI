"""Which model thinks on the graphics card, how much of the card it may take, and if it does not use the
card, why. Each card is tried once, and what was measured counts from then on.
"""
import copy
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from . import hardware
from .hardware import WINDOWS
from .llm import ModelError
from .transfers import Transfer

BIG, SMALL, TINY, HUGE = "qwen3.5:9b", "qwen3.5:4b", "qwen3.5:2b", "qwen3.5:27b"
DOWNLOAD = {HUGE: 17, BIG: 6.6, SMALL: 3.4, TINY: 2.7}  # GB. The best one first.
# GB on the card with 16384 tokens at once, with the picture part and room to work. Rounded up, and replaced by
# what is measured on this card.
NEEDS = {HUGE: 20, BIG: 8, SMALL: 5, TINY: 4}
# For each choice: the best model it may be, how much it can hold at once (tokens), and for how many minutes
# after an answer it stays on the card.
LEVELS = {"light": (SMALL, 16384, 5), "normal": (BIG, 16384, 15), "all": (HUGE, 32768, 60)}
HOT, COOLER = 83, 75  # Degrees Celsius. Cards slow themselves down a little above this.
OLD_NVIDIA, NEW_OLLAMA = 551, (0, 30)  # Ollama's docs/windows.mdx; before 0.30 Vulkan (AMD, Intel) was off by itself.
HIDERS = ("CUDA_VISIBLE_DEVICES", "GGML_VK_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES", "OLLAMA_LLM_LIBRARY")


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


def kept_free(memory):
    """GB of a card that Spedicus never takes: for the screen, the browser and what else is open."""
    return max(1, memory / 8)


class Graphics:
    """How much of the graphics card Spedicus may use, and how it is going."""

    def __init__(self, llm, home, model=None, context=None):
        self.llm, self.home, self.path = llm, Path(home), Path(home) / "graphics.json"
        self.own = copy.copy(llm)  # For questions meanwhile: Stop closes the connection of the other one.
        self.model, self.context = model, context  # What the owner asked for at the start goes first.
        self.level, self.doing, self.problem, self.note = "light", "", "", ""
        self.lock, self.warm = threading.Lock(), lambda: None  # warm() has the model read its instructions; see Spedicus.py.
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            self.level = saved["level"] if saved["level"] in LEVELS else "light"
        except (OSError, ValueError, KeyError, TypeError):
            saved = {}
        self.cards, self.trouble = hardware.cards()
        self.ram = hardware.ram()
        # What was measured belongs to one card. With another one, or in another computer, it starts anew.
        self.known = saved["known"] if saved.get("card") == self._sign() and isinstance(saved.get("known"), dict) else {}
        self.seen = bool(self.known) and saved.get("seen") is True
        llm.before = self.choose

    def _sign(self):
        return f"{self.cards[0]['name']}, {self.cards[0]['memory'] or 0:.0f} GB" if self.cards else "none"

    def _save(self):
        self.path.write_text(json.dumps({"level": self.level, "card": self._sign(), "known": self.known, "seen": self.seen}), encoding="utf-8")

    def most(self):
        """GB that Spedicus may ever have on this card, whatever is chosen. 0 if there is no card to speak of."""
        memory = self.cards[0]["memory"] or 0 if self.cards else 0
        return max(0, memory - kept_free(memory))

    def needs(self, model, context):
        """GB that a model takes: measured on this card, or else an estimate. A longer memory takes more."""
        if known := self.known.get(f"{model} {context}"):
            return known["gb"]
        return NEEDS.get(model, 0) + (context - 16384) / 16384 * NEEDS.get(model, 0) / 8

    def fits(self, model, context, room):
        return self.known.get(f"{model} {context}", {}).get("whole") is not False and self.needs(model, context) <= room

    def options(self, level=None):
        """The models a choice may use, the best one first: (name, how much it holds at once)."""
        best, context, _ = LEVELS[level or self.level]
        names = list(DOWNLOAD)
        return [(name, size) for name in names[names.index(best):] for size in dict.fromkeys((context, 16384))]

    def wanted(self, level=None):
        """(model, how much it holds at once, whether it can be on the card) if nothing else used the card."""
        context = self.context or LEVELS[level or self.level][1]
        if self.model:
            return self.model, context, bool(self.cards)
        for model, size in self.options(level):
            if self.fits(model, size, self.most()):
                return model, self.context or size, True
        # Then on the processor, and the card stays out of it: a model that is only partly on a card fills it to the brim.
        return SMALL if (self.ram or 16) >= 7 else TINY, self.context or 16384, False

    def _loaded(self):
        return self.own.loaded() if hasattr(self.own, "loaded") else {}

    def _has(self, model):
        try:
            return self.own.installed(model)
        except ModelError:
            return False

    def _ours(self):
        return sum(vram for name, (_, vram) in self._loaded().items() if name in {*DOWNLOAD, self.llm.model}) / 2 ** 30

    def room(self):
        """GB on the card that Spedicus may have right now, or None if other programs cannot be asked about. Never more
        than most(), and a little of what is free stays free."""
        free = hardware.look(self.cards[0])[0] if self.cards else None
        return None if free is None else max(0, min(self.most(), free + self._ours() - 0.5))

    def choose(self):
        """Just before a model is loaded: which one, how large, and for how long. A game that is open goes first."""
        (model, context, card), room, self.note = self.wanted(), self.room(), ""
        if room is None:
            room = self.most()
        if not self.model:
            if not self._has(model):
                other = next((m for m in DOWNLOAD if m != model and self._has(m) and (not card or self.fits(m, 16384, self.most()))), None)
                if other:  # Several GB are never fetched without asking.
                    self.note = (f"The model for this choice, {model}, is not downloaded, so Spedicus uses {other}. "
                                 "Choose it again in Settings to download it.")
                    model, context = other, self.context or 16384
                elif small := next((m for m in reversed(DOWNLOAD) if self._has(m)), None):
                    self.note = (f"{small} does not fit on this card with room to spare, so it thinks on the processor, which is slow. "
                                 f"{model} fits: choose it in Settings to download it.")
                    model, context, card = small, self.context or 16384, False
            if card and not self.fits(model, context, room):
                less = next(((m, c) for m, c in self.options() if self._has(m) and self.fits(m, c, room)), None)
                if less:
                    model, context = less[0], self.context or less[1]
                    self.note = f"Other programs leave {room:.0f} GB of the card for Spedicus, so it uses a smaller model for now."
                else:
                    card = False
                    model = next((m for m in (SMALL, TINY) if self._has(m)), model)
                    self.note = (f"Other programs, such as a game, leave only {room:.1f} GB of the card for Spedicus and it needs about "
                                 f"{self.needs(model, context):.0f}, so it thinks on the processor and leaves the card alone. That is slow. "
                                 "Close them for quick answers.")
        for name in self._loaded():
            if name in {*DOWNLOAD} - {model}:  # It would push this one off the card.
                self.own.unload(name)
        self.llm.model, self.llm.context, self.llm.keep = model, context, LEVELS[self.level][2]
        self.llm.layers = None if card else 0

    def meet(self, tell=lambda text: None, anew=True):
        """Try the card: load the model for the current choice, measure what it takes and how quick it is, and go a step
        down if it does not fit. The caller has the model for itself."""
        if anew:
            tell("Looking for the graphics card…")
            self.cards, self.trouble = hardware.cards()
            self.known = {}
        for _ in range(4):
            for name in self._loaded():
                if name in {*DOWNLOAD, self.llm.model}:
                    self.own.unload(name)
            free, _ = hardware.look(self.cards[0]) if self.cards else (None, None)
            self.choose()
            tell(f"Trying {self.llm.model} on {self.cards[0]['name'] if self.llm.layers is None and self.cards else 'the processor'}…")
            self.warm()
            size, vram = next((v for k, v in self._loaded().items() if k in (self.llm.model, f"{self.llm.model}:latest")), (0, 0))
            tell("Measuring how quick it is…")
            for _ in self.llm.chat([{"role": "user", "content": "Count from 1 to 30."}], [], limit=80, steady=True):
                pass
            left, heat = hardware.look(self.cards[0]) if self.cards else (None, None)
            size, vram = size / 2 ** 30, vram / 2 ** 30
            result = {"gb": round(size, 1), "whole": False, "speed": round(self.llm.speed or 0), "heat": heat}
            if self.llm.layers == 0 or not self.cards or vram <= 0.01 * size:  # Then status() says why.
                self.known["processor"] = result
                break
            # What the card itself counts has everything in it, but other programs can come and go meanwhile.
            taken = max(vram, min(free - left, size * 1.6) if left is not None and free is not None else 0)
            whole = vram >= 0.99 * size and taken <= self.most()
            self.known[f"{self.llm.model} {self.llm.context}"] = {**result, "gb": round(max(taken, size), 1), "whole": whole}
            if whole or self.model:
                break
        self._save()

    def check(self, desk, anew=True):
        """The same from the page, with the owner watching."""
        with self.lock:
            if self.doing:
                raise ValueError("Spedicus is already busy with that.")
            if not desk.take():
                raise ValueError("Spedicus is still working. Check the card when it is done.")
            self.doing, self.problem, self.seen = "Looking at the graphics card…", "", True

        def tell(text):
            self.doing = text

        def work():
            try:
                self.meet(tell, anew)
            except (ModelError, OSError) as exc:
                self.problem = f"The check stopped: {exc}"
            finally:
                self.doing = ""
                desk.leave()
        threading.Thread(target=work, daemon=True).start()

    def for_pictures(self, stopping, tell):
        """GB that a picture program may have on the card now, after the model has left it: 0 is too little to try, and
        None is not known. If the card is very warm, it cools down first."""
        if not self.cards:
            return None
        for wait in range(36):
            free, heat = hardware.look(self.cards[0])
            if heat is None or heat < (COOLER if wait else HOT) or stopping.is_set():
                break
            tell(f"The graphics card is {heat:.0f} °C. Letting it cool down first.")
            stopping.wait(5)
        room = self.most() if free is None else min(self.most(), free - 0.5)
        return round(room, 1) if room >= 2.5 else 0

    def set(self, level, desk, download=False):
        """The owner's choice. Returns the GB to download if that has to be agreed to first."""
        if level not in LEVELS:
            raise ValueError("That is not one of the choices.")
        model = self.wanted(level)[0]
        if not self._has(model) and model in DOWNLOAD:
            if not download:
                return DOWNLOAD[model]
            with self.lock:
                if self.doing:
                    raise ValueError("Spedicus is already busy with a model.")
                self.doing, self.problem = f"Downloading {model}…", ""
            threading.Thread(target=self._fetch, args=(level, model, desk), daemon=True).start()
            return 0
        self._use(level, desk)
        return 0

    def _use(self, level, desk):
        self.level = level
        self._save()
        self.llm.until = 0  # Also if it is busy: then this counts from the next question.
        model, context, _ = self.wanted()
        if f"{model} {context}" not in self.known:  # The first time with this choice.
            try:
                return self.check(desk, anew=False)
            except ValueError:
                return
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
            self.doing = ""
            self._use(level, desk)
        except (ModelError, OSError) as exc:
            self.doing = ""
            self.problem = f"The download did not work: {exc}. Choose it again to go on where it stopped."

    def free(self, desk):
        """Give the memory back now."""
        if not desk.take():
            raise ValueError("Spedicus is still working. Stop it first.")
        try:
            for name in self._loaded():
                if name in {*DOWNLOAD, self.llm.model, f"{self.llm.model}:latest"}:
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
        driver = hardware._number(".".join(card["driver"].split(".")[:2])) if card["driver"] else None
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
        if card["memory"] and self.most() < held:
            return ("The card is too small for this model.", f"Choose Light in Settings, or start with a smaller model: Spedicus.cmd --model {TINY}")
        room = self.room()
        if room is not None and room < self.needs(self.llm.model, self.llm.context or 16384):
            return f"Other programs leave only {room:.1f} GB of the card for Spedicus.", "Close games and other heavy programs, and start Spedicus again."
        return ("Ollama did not put it there, and does not say why.",
                "Restart the PC and start Spedicus again. If this stays, install Ollama again from ollama.com/download.")

    def _choices(self):
        """What each choice means on this card, in numbers."""
        for level, (_, _, minutes) in LEVELS.items():
            model, context, card = self.wanted(level)
            known = self.known.get(f"{model} {context}" if card else "processor", {})
            yield {"level": level, "model": model, "card": card, "gb": round(self.needs(model, context), 1), "measured": bool(known),
                   "speed": known.get("speed"), "words": context * 3 // 4000 * 1000, "minutes": minutes, "download": 0 if self._has(model) else DOWNLOAD.get(model, 0)}

    def status(self):
        """For the page and the start window, in plain words."""
        loaded = self._loaded()
        held = next((v for k, v in loaded.items() if k in (self.llm.model, f"{self.llm.model}:latest")), None)
        text, good, name = [], None, self.cards[0]["name"] if self.cards else "your graphics card"
        for card in self.cards:
            text.append(", ".join(filter(None, [card["name"], card["memory"] and f"{card['memory']:.0f} GB", card["driver"] and f"driver {card['driver']}"])))
        lines = []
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
            if not good and not self.note:
                if self.llm.layers == 0 and self.cards:
                    lines.append("The card is too small to hold a model and leave room for other programs, so Spedicus leaves it alone.")
                else:
                    lines += self._why(size, bool(self.cards) and share > 0.01)
                lines += [self.trouble] if self.trouble and self.trouble not in " ".join(lines) else []
        gauge = None
        if self.cards and self.cards[0]["memory"]:
            memory = self.cards[0]["memory"]
            free, heat = hardware.look(self.cards[0]) if self.cards[0]["brand"] == "NVIDIA" or not WINDOWS else (None, None)  # Else it takes seconds.
            ours = sum(v for k, (_, v) in loaded.items() if k in {*DOWNLOAD, self.llm.model}) / 2 ** 30
            if ours:  # Ollama leaves out a little of what the card itself counts.
                ours = max(ours, min(self.known.get(f"{self.llm.model} {self.llm.context}", {}).get("gb", 0), ours * 1.6))
            gauge = {"name": name, "memory": round(memory, 1), "ours": round(ours, 1), "most": round(self.most(), 1), "kept": round(kept_free(memory), 1),
                     "others": None if free is None else round(max(0, memory - free - ours), 1), "heat": heat}
        return {"text": ["Graphics card: " + ("; ".join(text) or "none found") + "."] + lines + ([self.note] if self.note else []),
                "good": good, "level": self.level, "doing": self.doing, "problem": self.problem, "gauge": gauge, "choices": list(self._choices()),
                "checked": bool(self.known), "seen": self.seen, "fixed": self.model or "", "model": self.llm.model, "minutes": LEVELS[self.level][2]}
