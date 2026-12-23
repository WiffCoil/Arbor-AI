# Arbor agent

An AI agent on your own PC. You type a task in the browser and it does it, showing
each step. It uses a free open model run by [Ollama](https://ollama.com), so there
are no credits, and after the first download it works offline.

## Start it (Windows)

1. Install [Python](https://www.python.org/downloads/) 3.10 or later.
2. Install [Ollama](https://ollama.com/download).
3. Double-click `Arbor.cmd` in this folder. (Or run `python Arbor.py`.)

The first start downloads the model, about 3 to 7 GB. Arbor then loads it, and your browser then opens at
http://127.0.0.1:7860. Close the black window to quit.

On Mac or Linux, run `python3 Arbor.py`.

## Things to try

- Sort my downloads folder by type
- Make a web page about my cat and open it
- Which files in my Documents folder are the biggest?
- Remember that I like short answers

**Thinking** sets when it reasons before acting. *When stuck* does so only after
something goes wrong. *Always* is slower but can help with puzzles and tricky tasks.

## Before you rely on it

- **It never asks permission.** It can change or delete anything your user account can.
  It starts in `Arbor-Workspace` in your home folder but can go anywhere. Keep backups
  of anything you care about.
- Small local models make mistakes and sometimes say a job is done when it is not.
  Click a step to see what really happened.
- Every action is saved in `.arbor/actions.jsonl` in your home folder, and what it
  remembers about you in `.arbor/memory.json`. Both are plain text you can edit or delete.

## If it is slow

Look at the line at the top of the page after your first message.

- **"not fully on graphics card (slow)"**: part of the model runs on your processor.
  Close games and other programs that use the graphics card and restart Arbor. If it
  still says so, use a smaller model.
- **"all on graphics card"**, but slow: set Thinking to *Never*, or use a smaller model.

Arbor picks its model from the size of your NVIDIA card: `qwen3.5:9b` above 9 GB,
otherwise `qwen3.5:4b`. The 9B model needs about 8 GB for itself, so on an 8 GB card it
spills onto the processor. Other brands of card are not detected and get the 4B model.
To choose for yourself:

```
python Arbor.py --model qwen3.5:9b
python Arbor.py --model qwen3.5:2b
```

Any Ollama model that lists "tools" works. `--context 8192` saves a little memory, but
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
