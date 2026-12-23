# Spedicus Core v0.4 CPU training

This run continued the 151,872-parameter v0.3 checkpoint for 10,000 updates.
Each update sampled 24 examples with replacement. The sampler used 33,894
math and logic problems and 16 short project and greeting pairs repeated 120 times.
Only answer tokens contributed to the loss. The first 256 evaluation questions
from the earlier curriculum were excluded, along with 500 validation problems and
500 separate test problems. These splits share templates and operand ranges.

Validation answer loss fell from 0.7985 to a minimum of 0.3525 nats
at update 10000. This checkpoint was selected before scoring the fresh test set.

| Fresh questions | v0.3 | v0.4 |
|---|---:|---:|
| Addition | 0/100 | 17/100 |
| Subtraction | 3/100 | 59/100 |
| Multiplication | 0/100 | 3/100 |
| Greater than | 86/100 | 100/100 |
| Both even | 76/100 | 100/100 |
| Total | 165/500 | 279/500 |

Greedy decoding gave 16/16 exact matches on the repeated project
and greeting pairs. These are memorization checks. The benchmark does not
measure general conversation, independent learning or performance on new topics.

## Run the model

After installing Python and PyTorch, put the supplied v0.4 checkpoint in the
repository root. The downloadable bundle already includes it.

```powershell
python scripts/core_chat.py
python scripts/score_core.py arbor-core-v0.4.pt
```

Each prompt is independent and must fit 64 bytes including the chat template.
The CPU script uses no hosted model or API. It does not train during chat.

## Reproduce training

Use a separate output folder and the v0.3 demo weights with PyTorch 2.10.0 CPU.

```powershell
python scripts/extend_core.py arbor-core-v0.3-demo.pt runs/extended
python scripts/score_core.py runs/extended/best.pt
```

The trainer saves weights every 500 steps. A STOP file inside the run directory
ends training at the next checkpoint. Starting another run from saved weights
starts a new optimizer schedule. This script uses three CPU threads.
