# CPU proof-of-concept training report

This is a bounded development experiment, not a general-purpose model release.
Training took place in a separate Linux CPU workspace using PyTorch 2.10.0+cpu,
not on the user's Windows PC or NVIDIA GPU.

## Configuration

- Random initialization; Spedicus decoder-only transformer, UTF-8 byte tokenizer.
- `cpu-smoke` profile: 151,872 parameters, 2 layers, width 64, context 64 bytes.
- Deterministic curriculum seed 42, 2,068 training examples (including 20
  project self-knowledge examples) and 256 held-out arithmetic/logic examples.
- 16 fixed held-out byte windows at each evaluation; batch size 2; AdamW.
- Trained to 400 steps, then resumed from the checkpoint to 1,500 total steps.
- Model weights and training artifacts were not committed; this report states
  the observed metrics. The 8 GiB GPU profile is a separate configuration.

## Results

| Optimizer steps | Held-out next-byte cross-entropy (nats) | Greedy exact-match, first 32 held-out questions |
| ---: | ---: | ---: |
| 0 | 5.5381 | Not measured |
| 400 | 1.2229 | 0/32 (0%) |
| 1,500 | 0.4472 | 4/32 (12.5%) |

Reports from the fixed validation windows show that the model learned many
surface patterns in the curriculum. However, the 12.5% exact-match result shows
that generated answers remain unreliable. The held-out questions use the same
synthetic templates and numeric range as the training data; they are not an
independent general-language benchmark. No claim of autonomous self-improvement,
reliable self-knowledge, or capable abliteration is supported by these results.

The 12-test CPU suite passed, including checkpoint restoration, changed-corpus
rejection, deterministic validation positions, STOP-file detection, and mocked
thermal limits. Actual Windows PowerShell execution and CUDA/temperature
telemetry on a physical GPU remain unverified.

## Reproduce locally

From the repository root after installing PyTorch:

```bash
python scripts/build_curriculum.py --output-dir data/curriculum
python scripts/autotrain.py --profile cpu-smoke --data data/curriculum/train.txt --validation data/curriculum/validation.txt --run-dir runs/local-proof --max-hours 0.1 --max-steps 400 --eval-every 50 --save-every 50 --step-rest 0 --cpu-threads 3
python scripts/evaluate_curriculum.py --model runs/local-proof/best.pt --limit 32
python scripts/autotrain.py --resume --profile cpu-smoke --data data/curriculum/train.txt --validation data/curriculum/validation.txt --run-dir runs/local-proof --max-hours 0.1 --max-steps 1500 --eval-every 50 --save-every 50 --step-rest 0 --cpu-threads 3
python scripts/evaluate_curriculum.py --model runs/local-proof/best.pt --limit 32
```

Numerical results and runtime can differ across machines and PyTorch builds.
For the next experiment, use substantially larger licensed training data,
instruction tuning, and separately test generated project facts and reasoning.

## v0.3 — additional answer-only training

Starting from the 1,500-step independent CPU checkpoint, an additional
600 supervised optimization steps trained only on assistant-answer tokens
using the training split. The 64-byte context excluded 18 longer examples
(2,050 of 2,068 usable). No third-party language-model weights were used.

| Checkpoint | First 32 held-out questions | All 256 held-out questions |
| --- | ---: | ---: |
| 1,500-step pretraining | 4/32 (12.5%) | 57/256 (22.3%) |
| +600 answer-only steps | 11/32 (34.4%) | 80/256 (31.25%) |

On the remaining 224 prompts (excluding the initially examined 32), accuracy
rose from 53/224 to 69/224. These prompts were excluded from example training;
the validation split was used to select pretraining checkpoints, so this is
not a fully independent test set. Self-knowledge remains unreliable: for
example, the tuned model returned "Arbo." when asked its name and "40" for
12 + 8. This is not a completed assistant.

To reproduce the additional stage:

```bash
python scripts/prepare_instructions.py --output runs/local-proof/train-instructions.jsonl
python scripts/finetune.py --input runs/local-proof/best.pt --examples runs/local-proof/train-instructions.jsonl --output runs/local-proof/instruction.pt --steps 600 --batch-size 8 --device cpu
python scripts/evaluate_curriculum.py --model runs/local-proof/instruction.pt --limit 256
```

Use a new output path if it already exists. The new preparation tool rejects
duplicate and overlapping train/validation prompts and refuses to overwrite
its output. Keep validation data separate from training.
