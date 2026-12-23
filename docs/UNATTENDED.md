# Local, resumable training on Windows

Spedicus is an independent byte-level transformer initialized from random weights.
It does not rely on a cloud language model or paid inference service. This
experimental training loop repeatedly learns from data that you deliberately
provide, evaluates it on held-out text, saves improvements, and stops within
configured resource budgets.

It is **not** a self-aware or autonomously self-improving general assistant.
The small built-in curriculum teaches project facts and exercises with
deterministically verifiable answers. It is a starting point and a pipeline
test, not enough data to learn broad language skills. A lower validation loss
means better prediction of that particular held-out text; it does not certify
factual accuracy, useful chat behavior, or safety.

## Hardware and setup

The GPU profile is intentionally sized for a conservative **8 GiB NVIDIA GPU**
rather than filling a larger card (e.g., an RTX 3070-class memory budget). Actual
compatibility depends on your installed GPU, drivers, available memory, cooling,
and other applications. No overclocking, GPU power-limit changes, administrator
rights, drivers, startup entries, or scheduled tasks are created by the launcher.

1. Install [Python](https://www.python.org/downloads/windows/) and
   [Git for Windows](https://git-scm.com/download/win) (if cloning the repo).
   If GPU training is intended, confirm an up-to-date driver compatible with
   your chosen PyTorch build through the vendor's official support channels.
2. Open PowerShell in the project folder. Create an isolated environment:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   ```

3. For GPU training, use the current [official PyTorch installer selector](https://pytorch.org/get-started/locally/)
   (Windows, Pip, Python, a CUDA build compatible with your NVIDIA driver).
   Run the generated installation command using `.\.venv\Scripts\python.exe -m pip`
   rather than a different Python environment. A CPU-only PyTorch installation
   is fine for the tiny CPU smoke test, but not the GPU profile.

   The remaining repository requirements can be ensured with:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe scripts\hardware_check.py
   nvidia-smi
   ```

4. Close other GPU-intensive applications. Check that the hardware diagnostic
   reports CUDA availability and your actual GPU model/memory. Keep the first
   session attended so you can verify the temperature readings, available memory,
   and cooling behavior before trusting unattended use.

Installation downloads tools; training itself does not need internet access
and does not download data, upload chat/weights, or use API credits. Running
training does consume your machine's electricity, disk space, and compute time.

## Start small, then run a longer session

From the repository root:

```powershell
# Tiny CPU-only end-to-end check.
.\Start-Training.ps1 -CpuSmoke

# Conservative GPU check with a limited target of 100 optimizer steps.
.\Start-Training.ps1 -MaxHours 0.25 -MaxSteps 100
```

The GPU check starts a run from random weights if no checkpoint exists. Once
the result looks healthy, start a longer, still bounded session:

```powershell
.\Start-Training.ps1
```

The launcher automatically resumes its matching `latest.pt` if present. Default
GPU-session limits are **4 hours and 3,000 cumulative optimizer steps**. If the
previous session already reached the step cap, increase the cumulative target
explicitly (e.g., `-MaxSteps 6000`). You can request up to 12 hours in one
invocation using `-MaxHours`; the launcher is not an indefinite background
service. Early stopping, stop requests, and resource checks may end the run
before either configured limit.

Leave the terminal and computer running; a sleeping, shut-down, restarted, or
disconnected process will stop training. Windows will not wake itself or
restart training upon reboot. After any interrupted session, start the process
again to resume from the last complete checkpoint, provided the corpus and
settings still match. A forced process termination may leave `.training.lock`
in the run directory. Only if you have verified that **no training process
for that run is still active**, remove the stale lock before restarting.
Don't run multiple trainers on the same GPU.

The CPU check is a separate run (`runs/cpu-smoke`), not a GPU fallback; it
does not modify the GPU checkpoint. Never assume the CPU smoke test validates
your actual GPU hardware.

If PowerShell script execution is restricted, follow your organization's policy
or run the Python scripts directly; don't disable machine-wide security settings
to start training.

## Data and learning

By default the launcher creates `data/curriculum/train.txt`, a separate
`validation.txt`, and their provenance manifest once using
`scripts/build_curriculum.py`. It won't overwrite existing curriculum files.
This data is local and intentionally limited. The model does not invent or
grade its own answers for use as training targets; it cannot reliably improve
by blindly learning from its own generated text.

For real pretraining, prepare distinct UTF-8 text files from sources you own or
have the rights to train on. The trainer's default per-file input budget is
32 MiB; it loads the corpus locally and will reject oversized files. Keep the held-out validation file representative,
but separate from training examples. Avoid personal information, copyrighted
material without permission, and secrets. Use your own files by specifying both
paths:

```powershell
.\Start-Training.ps1 -TrainFile 'C:\AI-data\train.txt' -ValidationFile 'C:\AI-data\validation.txt'
```

A resumed run should use the exact same text and profile. The trainer must
reject mismatched data rather than silently resume on another dataset. To
begin a different training experiment, deliberately archive the old run
directory before starting again (after ensuring the trainer is stopped).
No private training data or model checkpoints should be committed to GitHub.

## Safety controls and limits

- The default GPU profile starts one training process using conservative
  micro-batches and a 4 GiB PyTorch allocator budget. This is **not** a hard cap
  on total GPU memory, utilization, board power, or temperature; other
  processes and non-PyTorch allocations can use additional resources.
- GPU training uses `nvidia-smi` telemetry with a 75 °C stop threshold.
  Training should fail closed if it cannot monitor the temperature. A
  software-controlled threshold cannot guarantee protection from overheating
  or other hardware faults. Keep your manufacturer's thermal protections in
  place and verify cooling; never ignore abnormal noise, heat, or instability.
- Sessions are finite, and training stops on validation stagnation. Best
  weights are saved separately from the latest resumable state. A high
  validation score on a tiny curriculum is no substitute for independent
  evaluation on unfamiliar questions.
- A stop request is written as a `STOP` file. The trainer checks that file
  at training boundaries and saves resumable state before stopping. A
  system crash or forced shutdown can still lose progress since the last
  complete checkpoint.
- The launcher never installs an unattended service or starts training during
  boot. You choose when to begin each run.

## Stop, resume, and check progress

In another PowerShell window, from the same repository root:

```powershell
.\STOP-TRAINING.ps1
# For a CPU-only test instead:
.\STOP-TRAINING.ps1 -CpuSmoke
```

Wait for the trainer to finish and acknowledge the stop. The STOP file remains
as an explicit stop request. When you want to start again:

```powershell
.\Start-Training.ps1 -ResumeAfterStop
```

GPU checkpoints are kept in `runs/gpu8` (CPU test: `runs/cpu-smoke`).
`latest.pt` is for continuing training, while `best.pt` stores the best
observed validation candidate. Inspect the trainer's progress output and
validation loss before treating a checkpoint as an improvement. The
`metrics.jsonl` file records validation measurements. Once early stopping
triggers, further training requires a deliberately new experiment rather
than automatically continuing past the stop criterion.

To sample the best saved candidate after training (explicit CPU inference
avoids competing for GPU resources):

```powershell
.\.venv\Scripts\python.exe scripts\chat.py --model runs\gpu8\best.pt --device cpu
```

The sampled text may still be incoherent; test the checkpoint on unfamiliar
questions before depending on it.

**Important:** An early scratch model will normally emit incoherent text.
Even after learning the starter curriculum, it won't be comparable to a
modern general-purpose LLM. More carefully licensed data, better tokenization,
training time, architecture development, and evaluations are required for that
goal.

### Check actual generated answers

Once a checkpoint exists, run a bounded greedy-generation benchmark on the
held-out starter arithmetic and logic prompts. It runs on the CPU and prints
expected answers, generated answers, and strict exact-match accuracy:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_curriculum.py --model runs/gpu8/best.pt --limit 32
```

This small benchmark detects obvious failures that decreasing token loss can
hide. It is not a test of general intelligence or an independent benchmark
outside the synthetic curriculum distribution. Do not compare it with a
custom corpus unless your validation file uses the same User/Assistant format.
