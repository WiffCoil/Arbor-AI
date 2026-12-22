# CPU proof-of-concept training report

This is a bounded development experiment, not a general-purpose model release.
Training took place in a separate Linux CPU workspace using PyTorch 2.10.0+cpu,
not on the user's Windows PC or NVIDIA GPU.

## Configuration

- Random initialization; Arbor decoder-only transformer, UTF-8 byte tokenizer.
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
