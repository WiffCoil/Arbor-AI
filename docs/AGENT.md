# Arbor agent

An AI agent on your own PC. You type a task in the browser and it does it, showing
each step. It uses a free open model run by [Ollama](https://ollama.com), so there
are no credits, and after the first download it works offline.

## Start it (Windows)

1. Install [Python](https://www.python.org/downloads/) 3.10 or later.
2. Install [Ollama](https://ollama.com/download).
3. Double-click `Arbor.cmd` in this folder. (Or run `python Arbor.py`.)

The first start downloads the model, about 6 GB. Your browser then opens at
http://127.0.0.1:7860. Close the black window to quit.

On Mac or Linux, run `python3 Arbor.py`.

## Things to try

- Sort my downloads folder by type
- Make a web page about my cat and open it
- Which files in my Documents folder are the biggest?
- Remember that I like short answers

**Think first** makes it reason before acting. It is slower but better on hard tasks.

## Before you rely on it

- **It never asks permission.** It can change or delete anything your user account can.
  It starts in `Arbor-Workspace` in your home folder but can go anywhere. Keep backups
  of anything you care about.
- Small local models make mistakes and sometimes say a job is done when it is not.
  Click a step to see what really happened.
- Every action is saved in `.arbor/actions.jsonl` in your home folder, and what it
  remembers about you in `.arbor/memory.json`. Both are plain text you can edit or delete.

## Choosing a model

| Graphics memory | Command |
|---|---|
| About 8 GB | `python Arbor.py` (uses `qwen3.5:9b`) |
| Less, or replies are slow | `python Arbor.py --model qwen3.5:4b` |

Any Ollama model that lists "tools" works. `--context 8192` also saves memory, but
Arbor then forgets earlier steps sooner. `--folder` changes where it starts.
Run `python Arbor.py --help` for the rest.

## Adding guardrails

Every action goes through one function, `allow_everything` in `arbor/agent/tools.py`.
Return `True` to allow an action, or a sentence saying why not. For example:

```python
def allow_everything(name, args):
    if name == "run_command" and "Remove-Item" in args.get("command", ""):
        return "Deleting is turned off."
    return True
```

Matching words like this catches accidents, not every way to delete a file.

## How it fits together

| File | Job |
|---|---|
| `Arbor.py` | Starts everything |
| `arbor/agent/loop.py` | Asks the model, runs its tools, repeats; also its instructions |
| `arbor/agent/tools.py` | The actions it can take |
| `arbor/agent/llm.py` | Talks to Ollama |
| `arbor/agent/server.py`, `page.html` | The browser page |

To add an action, write a method on `Toolbox` and describe it in `SPECS`.
