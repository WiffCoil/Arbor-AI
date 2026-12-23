"""The actions Spedicus can take. Every one goes through Toolbox.run."""
import datetime
import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from ..basics import solve

WINDOWS = os.name == "nt"
SHELL = "powershell" if WINDOWS else shutil.which("bash") or "/bin/sh"
LIMIT = 6000  # Characters of a result shown to the model.


def allow_everything(name, args):
    """GUARDRAILS GO HERE. Return True to allow, or a reason (text) to refuse."""
    return True


def shorten(text, limit=LIMIT):
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n[... {len(text) - 2 * half} characters left out ...]\n{text[-half:]}"


def _spec(name, description, required, **properties):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "required": required, "properties": {
            key: {"type": kind, "description": text}
            for key, (kind, text) in properties.items()}}}}


_MOVE = _spec("move_files", "Move or rename any number of files in one go. Creates missing "
              "folders. Never overwrites.", ["moves"], moves=("array", "Every move to make."))
_MOVE["function"]["parameters"]["properties"]["moves"]["items"] = {
    "type": "object", "required": ["from", "to"], "properties": {
        "from": {"type": "string", "description": "Path now."},
        "to": {"type": "string", "description": "New path, including the file name."}}}

SPECS = [
    _spec("list_files", "List what is in a folder.", [],
          path=("string", "Folder path. Default: the current folder.")),
    _spec("read_file", "Read a text file. Long files come in parts.", ["path"],
          path=("string", "File path."),
          start_line=("integer", "First line to read. Default 1.")),
    _spec("write_file", "Create a text file, or replace all of its contents.",
          ["path", "content"], path=("string", "File path."),
          content=("string", "The complete contents of the file.")),
    _spec("edit_file", "Replace one exact piece of text in a file.",
          ["path", "old", "new"], path=("string", "File path."),
          old=("string", "Text to replace. Must appear exactly once."),
          new=("string", "Text to put in its place.")),
    _MOVE,
    _spec("run_command",
          f"Run a {Path(SHELL).name} command and return its output. "
          "Use this to run programs, and to copy, delete or search files. "
          "It cannot answer questions the command asks.", ["command"],
          command=("string", "The command."),
          timeout=("integer", "Seconds allowed. Default 120.")),
    _spec("math", "Get an exact answer to a calculation, equation or unit conversion.",
          ["question"], question=("string", "For example: 17 * 23, or solve 2x+3=11")),
    _spec("remember", "Save a lasting fact about the user for future chats.",
          ["fact"], fact=("string", "One short sentence, close to the user's own words.")),
    _spec("forget", "Remove a saved fact.", ["fact"],
          fact=("string", "The saved fact, word for word.")),
]


class Toolbox:
    def __init__(self, folder, home, approve=allow_everything):
        self.folder = Path(folder).expanduser().resolve()
        self.home = Path(home).expanduser().resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.home.mkdir(parents=True, exist_ok=True)
        self.approve = approve
        self.stopping = threading.Event()

    def run(self, name, args):
        """Do one action. Returns (worked, text); never raises for a bad action."""
        tool = {s["function"]["name"]: getattr(self, s["function"]["name"])
                for s in SPECS}.get(name)
        try:
            if tool is None:
                raise ValueError(f"There is no tool called {name}.")
            if not isinstance(args, dict):
                raise ValueError("Arguments must be named values.")
            verdict = self.approve(name, args)
            if verdict is not True:
                raise PermissionError(f"Not allowed: {verdict or 'refused'}")
            # Logged before it runs, so the log still shows an action that breaks Spedicus.
            self._log("start", name, args)
            worked, text = True, tool(**args)
        except Exception as exc:  # The model needs to see any failure to recover.
            worked, text = False, f"Error: {exc}"
        text = shorten(text)
        self._log("ok" if worked else "failed", name, args, text[:500])
        return worked, text

    def _log(self, status, name, args, result=None):
        entry = {"time": datetime.datetime.now().isoformat(timespec="seconds"),
                 "status": status, "tool": name, "args": args}
        if result is not None:
            entry["result"] = result
        with open(self.home / "actions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")

    def _path(self, path):
        return self.folder / Path(path).expanduser()

    def list_files(self, path="."):
        folder = self._path(path)
        items = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        lines = []
        for item in items[:200]:
            try:
                size = "" if item.is_dir() else f"  ({item.stat().st_size:,} bytes)"
            except OSError:
                size = "  (unreadable)"
            lines.append(item.name + ("/" if item.is_dir() else size))
        if len(items) > 200:
            lines.append(f"... and {len(items) - 200} more")
        return f"{folder}\n" + ("\n".join(lines) or "(empty)")

    def read_file(self, path, start_line=1):
        raw = self._path(path).read_bytes()
        if b"\0" in raw[:4096]:
            raise ValueError("This is not a text file.")
        lines = raw.decode("utf-8-sig", "replace").splitlines()
        start = max(1, int(start_line))
        shown, used = [], 0
        for line in lines[start - 1:]:
            if shown and used + len(line) > LIMIT - 200:
                break
            shown.append(line)
            used += len(line) + 1
        text = "\n".join(shown) or "(nothing here)"
        after = start + len(shown)
        if after <= len(lines):
            text += f"\n[{len(lines)} lines in total. Continue with start_line={after}]"
        return text

    def write_file(self, path, content):
        target = self._path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Saved {target} ({len(content)} characters)"

    def edit_file(self, path, old, new):
        target = self._path(path)
        # Bytes, so that Windows line endings elsewhere in the file survive.
        text = target.read_bytes().decode("utf-8")
        if "\r\n" in text:
            old, new = (s.replace("\r\n", "\n").replace("\n", "\r\n") for s in (old, new))
        count = text.count(old) if old else 0
        if count != 1:
            raise ValueError(f"The old text appears {count} times; it must appear once. "
                             "Read the file and copy the text exactly.")
        target.write_bytes(text.replace(old, new).encode("utf-8"))
        return f"Edited {target}"

    def move_files(self, moves):
        done, problems = 0, []
        for move in moves:
            source, target = self._path(move["from"]), self._path(move["to"])
            if move["to"].endswith(("/", "\\")) or target.is_dir():
                target = target / source.name
            try:
                if not source.exists():
                    raise ValueError("there is no such file")
                # Changing only capitals finds the file itself on Windows.
                if target.exists() and not target.samefile(source):
                    raise ValueError(f"{target} already exists")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(source, target)
                done += 1
            except (OSError, ValueError) as exc:
                problems.append(f"{move['from']}: {exc}")
        text = f"Moved {done} of {len(moves)}."
        if problems:
            raise RuntimeError(text + " Not moved:\n" + "\n".join(problems))
        return text

    def run_command(self, command, timeout=120):
        if WINDOWS:
            setup = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
            argv = [SHELL, "-NoProfile", "-NonInteractive", "-Command", setup + command]
            extra = {"creationflags": subprocess.CREATE_NO_WINDOW}
        else:
            argv, extra = [SHELL, "-c", command], {"start_new_session": True}
        # A file, not a pipe: a program left running in the background would
        # hold a pipe open and hang us.
        with tempfile.TemporaryFile() as out:
            process = subprocess.Popen(argv, cwd=self.folder, stdin=subprocess.DEVNULL,
                                       stdout=out, stderr=subprocess.STDOUT, **extra)
            deadline, ended = time.monotonic() + max(1, int(timeout)), ""
            while process.poll() is None:
                if self.stopping.is_set():
                    ended = "Stopped by the user."
                elif time.monotonic() > deadline:
                    ended = f"Stopped after {timeout} seconds."
                if ended:
                    self._kill(process)
                    break
                time.sleep(0.05)
            out.seek(0)
            text = out.read().decode("utf-8", "replace").strip()
        if ended or process.returncode:
            raise RuntimeError(f"{ended or f'Exit code {process.returncode}'}\n{text}".strip())
        return text or "(done, no output)"

    @staticmethod
    def _kill(process):
        """End a command and everything it started."""
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                           capture_output=True, check=False)
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.wait(timeout=10)

    def math(self, question):
        answer = solve(question)
        if answer is None:
            raise ValueError("Not a form the solver knows. Try a plain expression, "
                             "or use run_command to calculate it.")
        return answer

    def facts(self):
        try:
            return json.loads((self.home / "memory.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []

    def _save_facts(self, facts):
        target = self.home / "memory.json"
        draft = target.with_suffix(".tmp")
        draft.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
        draft.replace(target)

    def remember(self, fact):
        facts = self.facts()
        if fact not in facts:
            self._save_facts(facts + [fact])
        return "Remembered."

    def forget(self, fact):
        facts = self.facts()
        if fact not in facts:
            raise ValueError("No saved fact matches. Saved facts: " + json.dumps(facts))
        self._save_facts([f for f in facts if f != fact])
        return "Forgotten."
