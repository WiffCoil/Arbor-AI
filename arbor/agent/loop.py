"""The agent loop: ask the model, do what it asks, show it the result, repeat."""
import datetime
import json
import platform
from pathlib import Path

from .llm import ModelError
from .tools import SHELL, SPECS

MAX_STEPS = 40

PROMPT = """You are Arbor, an AI agent running on the user's own computer.
You act through tools. When asked to do something, do it with the tools instead of \
explaining how. Organizing, sorting or tidying files means moving the real files into \
subfolders, not writing a list of them. Look before you change things: list a folder or read a file first. \
After an error, work out why and try another way. Check that the work is really done, \
then say in a sentence or two what you did. Never claim something you have not done or seen. \
For ordinary conversation or questions, just answer.

Computer: {system}. Commands run in {shell}.
Current folder, where names like notes.txt are looked up: {folder}
User's home folder: {home}
Today: {today}"""


def _size(message):
    return len(json.dumps(message, ensure_ascii=False))


def fit(messages, budget):
    """Leave out the oldest steps so that the conversation fits the model.

    An assistant message and the results of its tool calls are one step and are
    dropped together. The latest request and the latest step always stay.
    """
    steps = []
    for message in messages:
        if message["role"] == "tool" and steps:
            steps[-1].append(message)
        else:
            steps.append([message])
    asked = max((i for i, s in enumerate(steps) if s[0]["role"] == "user"), default=0)
    total = sum(_size(m) for m in messages)
    keep = [True] * len(steps)
    for i, step in enumerate(steps[:-1]):
        if total <= budget:
            break
        if i != asked:
            keep[i] = False
            total -= sum(_size(m) for m in step)
    return [m for step, kept in zip(steps, keep) if kept for m in step]


class Agent:
    def __init__(self, llm, toolbox):
        self.llm = llm
        self.toolbox = toolbox
        self.messages = []

    def reset(self):
        self.messages = []

    def stop(self):
        self.toolbox.stopping.set()
        self.llm.cancel()

    def _system(self):
        text = PROMPT.format(
            system=platform.platform(), shell=Path(SHELL).name,
            folder=self.toolbox.folder, home=Path.home(),
            today=datetime.date.today().strftime("%A %d %B %Y"))
        facts = self.toolbox.facts()
        if facts:
            text += "\n\nWhat you remember about the user:\n" + "\n".join(f"- {f}" for f in facts)
        return {"role": "system", "content": text}

    def ask(self, text, think=False):
        """Work on a request, yielding events for the page to show."""
        self.toolbox.stopping.clear()
        self.messages.append({"role": "user", "content": text})
        try:
            yield from self._work(think)
        except ModelError as exc:
            yield {"type": "error", "text": str(exc)}

    def _work(self, think):
        stopping = self.toolbox.stopping
        for _ in range(MAX_STEPS):
            if stopping.is_set():
                yield {"type": "stopped"}
                return
            system = self._system()
            # Room for the reply and the tool list; about 3 characters per token.
            budget = int(self.llm.context * 0.7) * 3 - _size(system)
            reply = {"role": "assistant", "content": ""}
            calls = []
            for piece in self.llm.chat([system] + fit(self.messages, budget), SPECS, think):
                if stopping.is_set():
                    break
                if piece.get("thinking"):
                    reply["thinking"] = reply.get("thinking", "") + piece["thinking"]
                    yield {"type": "thinking", "text": piece["thinking"]}
                if piece.get("content"):
                    reply["content"] += piece["content"]
                    yield {"type": "text", "text": piece["content"]}
                calls += piece.get("tool_calls") or []
            if stopping.is_set():
                if reply["content"]:
                    self.messages.append(reply)
                yield {"type": "stopped"}
                return
            if calls:
                reply["tool_calls"] = calls
            self.messages.append(reply)
            if not calls:
                if not reply["content"].strip():
                    yield {"type": "error", "text": "The model gave an empty reply. Try asking again."}
                yield {"type": "done"}
                return
            for call in calls:
                name = call["function"]["name"]
                args = call["function"].get("arguments") or {}
                if stopping.is_set():  # Every call needs a result to stay in step.
                    worked, result = False, "Not run: stopped by the user."
                else:
                    yield {"type": "tool", "name": name, "args": args}
                    worked, result = self.toolbox.run(name, args)
                    yield {"type": "result", "ok": worked, "text": result}
                self.messages.append({"role": "tool", "tool_name": name, "content": result})
        yield {"type": "error", "text": f"Paused after {MAX_STEPS} steps. Say \"continue\" to carry on."}
