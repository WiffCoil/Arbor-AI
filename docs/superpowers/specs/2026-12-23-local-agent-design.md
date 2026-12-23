# Spedicus local agent: design

**Why.** The owner wants an AI agent that runs on their own PC with no paid
credits or hosted model. It starts without guardrails; they can be added later.

**Goals.** Open Spedicus in a browser, type a task, watch each step, stop any time.
It can read, write and edit files, run commands, use Spedicus's math solver and
remember facts between chats.

**Non-goals.** Training the agent's model; built-in web browsing; several users.
The from-scratch model and its scripts are a separate project and stay as is.

**Approaches**

| Way | Trade-off |
|---|---|
| Keep training Spedicus's own model | Good for learning; one PC cannot make it a capable agent |
| **Open model run by Ollama, with our own agent code (chosen)** | One installer, then offline; all agent code is ours and editable |
| An existing agent app | Fastest, but not the owner's own agent |

**Decisions**

- Python 3.10+ standard library only. Ollama's native `/api/chat` is used because
  it honours the context size (`num_ctx`).
- The default model is the largest that fits entirely on the graphics card:
  `qwen3.5:9b` above 9 GB, otherwise `qwen3.5:4b`. `--model` changes it.
- The model reads its instructions before the browser opens, and old steps are cut in
  big chunks, because re-reading is the main avoidable delay.
- It thinks only after a failed action by default; thinking costs 2 to 3 times as long.
- No approval prompts. Every action passes through `Toolbox.run`, which calls one
  `approve` function that currently always says yes. That is where guardrails go.
- Actions are logged to `~/.spedicus/actions.jsonl`. Work starts in
  `~/Spedicus-Workspace`; that is a starting place, not a fence.
- The page only answers requests from itself (Host and Origin checks). Without
  that, any website open in the browser could tell the agent to run commands.
- A request ends after 40 steps, so a confused model cannot loop forever.
