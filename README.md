# Spedicus AI

An AI agent that runs on your own PC. It works with your files, runs programs, looks things up
online, remembers what you tell it and can talk out loud. It uses a free open model, so there
are no accounts, credits or subscriptions, and your chats stay on your PC.

Under **World** it lives in a 3D place of its own: it chooses its body, builds, brings in 3D models,
learns from what works and slowly gets a character, which it also has in your chats. You can walk
around there and talk to it.

## Get it (Windows)

1. [Download it](https://github.com/WiffCoil/Arbor-AI/archive/refs/heads/main.zip). Right-click the
   file, choose **Extract All**, and open the new folder.
2. Double-click `Spedicus.cmd`. If Windows warns about an unknown program, choose **More info**,
   then **Run anyway**.
3. Say yes when it offers to install [Python](https://www.python.org/downloads/) and
   [Ollama](https://ollama.com/download), the two free programs it needs.

The first start downloads the model, about 3 to 7 GB. After that your browser opens by itself.
You only download Spedicus once: later versions come with the **Update** button on its page, and
your chats, memories and world stay.
A graphics card with 8 GB or more is best. It works without one, but slowly. **Settings** shows which
card it found, whether it is used, and lets you choose how much of it Spedicus may take.

**Know this first:** Spedicus does what you ask without checking with you first, and it can change
or delete anything you can. Small models also make mistakes. Keep backups of files you care about.

- [Guide](docs/AGENT.md): what it can do, making it faster, voice, guests
- [Stories](docs/AGENT.md#stories): it plans, writes and mends stories that hang together, and can practise
- [Cartoons](docs/AGENT.md#cartoons): it writes, draws and films a funny short cartoon from one sentence
- [How it learns](docs/LEARNING.md)
- [Task board](docs/ROADMAP.md)

The rest of this page is about a separate learning project in the same repository: a language
model trained from scratch.

# Independent local language model (experimental v0.6)

See [factor training and evaluation](docs/FACTORS.md) for v0.6, including how to run the trained checkpoint.

Run `python Basics.py` for offline math and logic with standard Python. See the [v0.5 guide](docs/BASICS.md) for examples, neural scores and solver limits.

An open-source, **from-random-initialization**, GPT-style decoder-only transformer. Runs
**entirely on your machine** after Python/PyTorch installation. No cloud model, paid
API, account, token credits, telemetry, or inference subscription is required.

**Reality check:** this repository contains a real model and training code, but **no
pretrained capable weights**. The tiny demo corpus only proves that the
training → checkpoint → local chat pipeline works. Training for a few hundred steps
on it does *not* produce a competent general assistant. More capable models require
much larger well-licensed corpora, hardware and substantial training time.

See the [v0.4 training results and CPU chat instructions](docs/CORE-V04.md) for the expanded run.

## Unattended local training (new in v0.2)

For the RTX 3070-class 8 GiB baseline, start with the
[Windows setup and training guide](docs/UNATTENDED.md). After
installing a CUDA-enabled PyTorch build and confirming your hardware:

```powershell
.\Start-Training.ps1 -CpuSmoke
.\Start-Training.ps1 -MaxHours 0.25 -MaxSteps 100
.\Start-Training.ps1
```

The trainer starts from random weights, uses a separate fixed held-out corpus,
saves best/latest checkpoints, resumes only with matching data/settings, and
stops after a bounded session, a manual stop request, or validation stagnation.
The default GPU profile uses one GPU, micro-batches of two, gradient accumulation,
a 4 GiB PyTorch allocator budget and a 75 °C polling threshold. These are
conservative software controls, not guarantees against hardware faults or a hard
cap on GPU power or all VRAM usage. Watch the first GPU session.

Run `STOP-TRAINING.ps1` from another PowerShell window to request a graceful stop.
The first curriculum has hand-authored project facts and deterministic
arithmetic/logic labels; it is *not* broad pretraining data and the model does not
grade or train itself on unchecked generated answers. It cannot autonomously
modify its code or acquire new facts. The separate trainer runs locally without
a cloud LLM, credits or API keys. See the guide for the exact limits and restart
instructions.

To chat with your best local checkpoint:

```powershell
.\.venv\Scripts\python.exe scripts/chat.py --model runs/gpu8/best.pt --device cpu
```

The [CPU training report](docs/TRAINING-REPORT.md) documents a real 1,500-step
experiment and a subsequent 600-step answer-only training stage.
The latter improved exact-match accuracy to 80/256 (31.25%) on held-out
synthetic problems; this is still an experimental model, not a capable chatbot.

## Architecture

- Autoregressive causal transformer, RMSNorm, multi-head self-attention (PyTorch SDPA), SwiGLU FFNs.
- Learned token/position embeddings, weight-tied language modeling head.
- Fully independent, fixed 256-token UTF-8 byte tokenizer (not third-party token weights).
- Training from **randomly initialized** weights; all scripts are editable.
- Optional supervised chat fine-tuning with local JSONL examples.
- Optional experimental refusal-direction suppression at inference ("abliteration").
- CLI chat and local-only browser chat at `127.0.0.1`.

## Windows PowerShell — Quick start

Install Python 3.10+ and Git (optional). Open PowerShell **inside this project folder**. The repository does not track model weights; first train a toy checkpoint using the commands below:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/train.py --data data/demo.txt --steps 200
.\.venv\Scripts\python.exe scripts/finetune.py --steps 150
.\.venv\Scripts\python.exe scripts/web_chat.py
```

Open http://127.0.0.1:7860 in your browser. For terminal chat instead:

```powershell
.\.venv\Scripts\python.exe scripts/chat.py
```

PyTorch is the only runtime dependency. The installation step downloads open-source
software; inference itself makes **no outbound network requests**. For NVIDIA GPU
acceleration, follow the current [official PyTorch installer](https://pytorch.org/get-started/locally/)
for your OS and CUDA configuration.

## Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/train.py --steps 200
.venv/bin/python scripts/finetune.py --steps 150
.venv/bin/python scripts/web_chat.py
```

## Real training data

Put **text you own or are licensed to train on** in a UTF-8 file, for example
`data/my-corpus.txt`, then:

```bash
python scripts/train.py --data data/my-corpus.txt --steps 5000 --context 128 --layers 4 --heads 4 --dim 256 --output checkpoints/arbor.pt
python scripts/finetune.py --input checkpoints/arbor.pt --examples data/chat_examples.jsonl --output checkpoints/arbor-chat.pt
python scripts/chat.py --model checkpoints/arbor-chat.pt
```

Choose dimensions and corpus size based on your hardware. The baseline model is
approximately a few hundred thousand parameters; even a 4-layer, 256-wide model
is not remotely a modern production LLM. Byte-level tokenization works for any
UTF-8 text but is less training-efficient than a well-trained BPE tokenizer.
Context is measured in **bytes**, not natural-language words.

Fine-tuning examples are one JSON object per line:

```json
{"prompt":"Hello","response":"Hello from Arbor AI."}
```

The sample chat examples are intentionally very few and simplistic. They are
insufficient for robust question answering. You can increase the context window
at **initial training**; it is fixed when the checkpoint is created.

## Experimental abliteration: optional

In research, "abliteration" usually means finding a learned refusal-related
activation direction in an instruction-tuned model and suppressing it. A model
trained from random weights on generic text typically **does not have a learned
refusal behavior or stable refusal direction**, so there is nothing meaningful
to ablate yet. It must first be trained well enough to exhibit refusal/
compliance distinctions. **This repo does not claim that its starter model is
already abliterated.**

To experiment **after your model actually develops learned refusal behavior**:

1. Create `data/refusals.txt`: one prompt per line that your model reliably refuses.
2. Create `data/ordinary.txt`: one harmless prompt per line that it answers.
3. Measure the difference of average last-token hidden states at a chosen layer:

```bash
python scripts/abliterate.py --model checkpoints/arbor-chat.pt --refusal-prompts data/refusals.txt --normal-prompts data/ordinary.txt --layer 0
```

4. Compare generation with and without the measured direction:

```bash
python scripts/chat.py --model checkpoints/arbor-chat.pt --abliteration checkpoints/refusal-direction.pt
```

This implements **inference-time projection** after a transformer layer, not
permanent weight editing. It is an exploratory implementation inspired by
[Arditi et al. (NeurIPS 2024)](https://arxiv.org/abs/2406.11717), **not** a
validated reproduction of the full published pipeline, and it may lower quality
or have no measurable effect. Evaluate it on separate held-out prompts.

## Local-only and privacy details

The browser UI binds explicitly to `127.0.0.1`; it is not reachable via other
network interfaces without intentional modifications. All model generation is
local. Prompts submitted to the local server are handled in memory. Treat
checkpoint files as software artifacts and load only files you trust. Git ignores
the `checkpoints/` folder to avoid uploading large files or private data.

## Repository

Source code is maintained at [WiffCoil/Arbor-AI](https://github.com/WiffCoil/Arbor-AI).
Checkpoints, generated curricula, metrics, and personal training data should remain local and are not committed.

## License

MIT; training-data and third-party dependencies retain their own licenses.

## Hardware sizing

Run `python scripts/hardware_check.py` (or your `.venv` Python executable) on
**your own computer** to inspect available CUDA GPU memory, CPU threads, and
Python/PyTorch versions without transmitting device information. Use the results
to pick model size, sequence length, and training batch size. CPU-only training
is possible but typically much slower than GPU training.

## Continuous integration

`.github/workflows/tests.yml` runs the model's unit tests on pushes to `main`
and pull requests. This runs on GitHub-hosted runners when the repository is
online; local **inference** remains entirely offline and independent of GitHub.
