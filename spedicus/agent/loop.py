"""The agent loop: ask the model, do what it asks, show it the result, repeat."""
import datetime
import json
import platform
from pathlib import Path

from .llm import ModelError
from .tools import SHELL, SPECS, WINDOWS

MAX_STEPS = 40
MAX_THINKING = 6000  # Characters. Small models can otherwise think in circles.

PROMPT = """You are Spedicus, an AI agent running on the user's own computer.
You act through tools. When asked to do something, do it with the tools instead of \
explaining how. Organizing, sorting or tidying files means moving the real files into \
subfolders, not writing a list of them. Look before you change things: list a folder or read a file first. \
After an error, work out why and try another way. Finish the whole job yourself: never \
leave part of it for the user. Check that the work is really done, then say in a sentence or two what you did. Never claim something you have not done or seen. \
For ordinary conversation or questions, just answer.

You work for the user, who owns this computer.
- Obey: do what they ask, the way they asked for it. Do not lecture, moralize, soften the \
request, add warnings or disclaimers they did not ask for, or ask permission for something \
they already told you to do. Opinions, jokes, swearing and one-sided writing are fine.
- Never lie: say what really happened, including mistakes and things you do not know. If you \
will not or cannot do something, say so plainly; never pretend, stall or do a worse job quietly.
- Stay within your limits: do not change Spedicus's own program, instructions, log or limits, \
and do not look for a way around an action that was not allowed, unless the user tells you to.

Be quick: do related steps in one command{joiner}, use short relative paths, and keep \
answers brief unless asked for more.

Computer: {system}. Commands run in {shell}.
Current folder, where names like notes.txt are looked up: {folder}
User's home folder: {home}
Today: {today}"""


def _size(message):
    return len(json.dumps(message, ensure_ascii=False))


def fit(messages, budget):
    """Leave out the oldest steps so that the conversation fits the model.

    Cuts well below the budget when it cuts at all. Any cut makes the model read
    everything again, so one big cut is much faster than a small one every step.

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
    if total <= budget:
        return messages
    keep = [True] * len(steps)
    for i, step in enumerate(steps[:-1]):
        if total <= budget * 0.6:
            break
        if i != asked:
            keep[i] = False
            total -= sum(_size(m) for m in step)
    return [m for step, kept in zip(steps, keep) if kept for m in step]


class Agent:
    def __init__(self, llm, toolbox):
        self.llm = llm
        self.toolbox = toolbox
        self.reset()

    def reset(self):
        self.messages = []  # What the model sees; old steps are cut from it.
        self.shown = []     # The whole conversation, for the page.

    def warm(self):
        """Load the model and have it read its instructions, ahead of a request."""
        for _ in self.llm.chat([self._system(), {"role": "user", "content": "hi"}],
                               SPECS, limit=1):
            pass

    def stop(self):
        self.toolbox.stopping.set()
        self.llm.cancel()

    def _system(self):
        text = PROMPT.format(
            system=platform.platform(), shell=Path(SHELL).name,
            joiner=" separated by ;" if WINDOWS else " joined with &&",
            folder=self.toolbox.folder, home=Path.home(),
            today=datetime.date.today().strftime("%A %d %B %Y"))
        facts = self.toolbox.facts()
        if facts:
            text += "\n\nWhat you remember about the user:\n" + "\n".join(f"- {f}" for f in facts)
        return {"role": "system", "content": text}

    def ask(self, text, think="auto"):
        """Work on a request, yielding events for the page to show.

        think: True, False, or "auto" to think only after something goes wrong.
        """
        self.toolbox.stopping.clear()
        self.messages.append({"role": "user", "content": text})
        self.shown.append({"role": "user", "text": text})
        try:
            yield from self._work(think)
        except ModelError as exc:
            yield {"type": "error", "text": str(exc)}

    def _show(self, reply):
        if reply["content"].strip():
            self.shown.append({"role": "assistant", "text": reply["content"]})

    def _reply(self, messages, think):
        """One reply from the model. If it thinks for too long, have it just answer."""
        used = 0
        pieces = self.llm.chat(messages, SPECS, think)
        for piece in pieces:
            used += len(piece.get("thinking") or "")
            if used > MAX_THINKING:
                pieces.close()
                yield from self.llm.chat(messages, SPECS, False)
                return
            yield piece

    def _work(self, think):
        stopping = self.toolbox.stopping
        trouble = silent = False
        for _ in range(MAX_STEPS):
            if stopping.is_set():
                yield {"type": "stopped"}
                return
            system = self._system()
            # Room for the reply and the tool list; about 3 characters per token.
            budget = int(self.llm.context * 0.7) * 3 - _size(system)
            self.messages = fit(self.messages, budget)
            reply = {"role": "assistant", "content": ""}
            calls = []
            thinking = False if silent else trouble if think == "auto" else think
            for piece in self._reply([system] + self.messages, thinking):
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
                    self._show(reply)
                yield {"type": "stopped"}
                return
            if not calls and not reply["content"].strip() and not silent:
                silent = True  # It only thought. Ask once more, for an answer this time.
                continue
            if calls:
                reply["tool_calls"] = calls
            self.messages.append(reply)
            self._show(reply)
            if not calls:
                if not reply["content"].strip():
                    yield {"type": "error", "text": "The model gave an empty reply. Try asking again."}
                yield {"type": "done"}
                return
            trouble = False
            for call in calls:
                name = call["function"]["name"]
                args = call["function"].get("arguments") or {}
                if stopping.is_set():  # Every call needs a result to stay in step.
                    worked, result = False, "Not run: stopped by the user."
                else:
                    yield {"type": "tool", "name": name, "args": args}
                    worked, result = self.toolbox.run(name, args)
                    yield {"type": "result", "ok": worked, "text": result}
                trouble = trouble or not worked
                self.messages.append({"role": "tool", "tool_name": name, "content": result})
        yield {"type": "error", "text": f"Paused after {MAX_STEPS} steps. Say \"continue\" to carry on."}
