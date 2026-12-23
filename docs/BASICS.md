# Spedicus Core v0.5

Extract the bundle and run Basics.cmd on Windows with Python 3.10+ installed,
or use `python Basics.py`. This mode works offline using the standard library.
It prints an unsupported-format message when the question falls outside the grammar.

| Try typing | Expected result |
|---|---|
| 3/4 + 1/6 | 11/12 |
| solve 2(x-1)=3 | x = 5/2 |
| 15% of 80 | 12 |
| sqrt(144) | 12 |
| mean of 2, 4, 9 | 5 |
| Is 23 prime? | Yes. |
| True AND NOT False | Yes. |
| All cats are animals. Luna is a cat. Is Luna an animal? | Yes. |
| next 1,1,2,3,5 | 8 (assuming sum of previous two) |
| area of a circle with radius 3 | 9π |
| 5 choose 2 | 10 |
| {1,2} union {2,3} | {1, 2, 3} |
| convert 2.5 km to m | 2500 m |
| probability of 3 out of 12 | 1/4 |

The solver accepts up to 256 characters. Use explicit parentheses and one
question per line. It covers bounded arithmetic, single-variable linear equations,
selected geometry, statistics, comparisons, number properties, Boolean operations
and a few deduction patterns. Ambiguous phrases, unfamiliar wording, multiple
unknowns and general proofs are outside its scope. Sequence answers are conditional.

## Neural chat

The downloadable ZIP includes arbor-core-v0.5.pt. The Git repository tracks
source only. With Python and PyTorch installed in the same environment, run
`python scripts/core_chat.py` from the extracted folder. Responses identify
the local solver or neural model. Use `--neural-only` to disable the solver.
Each neural query is independent with a 64-byte context. The experimental
model often guesses, especially on multiplication or unfamiliar questions.

## Results

Starting with v0.4, 4,500 more CPU updates sampled 24 examples each from the
previous training problems, project facts, and new integer division, parity and
Boolean prompts. Answer loss on 500 validation questions fell from 0.3525 to
0.3137 nats. The best checkpoint was step 4,500. The original 500 test
questions were reused for comparison and share templates with the training set.

| Correct out of 100 | v0.4 neural | v0.5 neural | v0.5 solver |
|---|---:|---:|---:|
| Addition | 17 | 37 | 100 |
| Subtraction | 59 | 67 | 100 |
| Multiplication | 3 | 6 | 100 |
| Greater than | 100 | 100 | 100 |
| Both even | 100 | 100 | 100 |
| Total out of 500 | 279 | 310 | 500 |

The solver also passed 380 supported-format exercises in 19 categories using
equivalent numeric and Boolean answers. These tests target specific templates.
The model memorized 16/16 practiced identity and greeting pairs. No broad
reasoning or general conversation benchmark was performed.

## Reproduce

Use PyTorch on CPU and the v0.4 bundle checkpoint. Use a fresh output directory.

```
python scripts/train_basics.py arbor-core-v0.4.pt runs/basic5
python scripts/score_core.py runs/basic5/best.pt
python scripts/check_basics.py
python -m unittest discover -s tests
```

Weights are saved every 250 steps. Create runs/basic5/STOP for a checkpointed
stop. A new training invocation starts a new optimizer schedule.
