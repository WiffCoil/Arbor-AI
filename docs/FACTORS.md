# Spedicus Core v0.6

Extract the entire ZIP and open a terminal in the extracted folder. Use Python 3.10+.
Run `python Basics.py` for offline calculations with no dependencies. Try these prompts.

- Is 7 a factor of 49?
- Is 85 divisible by 6?
- Factors of 36
- Factor pairs of 36
- Common factors of 24 and 36
- Greatest common factor of 24 and 36
- Least common multiple of 24 and 36

The new list, pair and common factor/multiple commands accept positive integers through 10,000.
Use /quit to exit. To try the actual checkpoint in the ZIP, run these commands.

```sh
python -m pip install -r requirements.txt
python scripts/core_chat.py
```

Chat labels local calculations and neural replies. Add `--neural-only` to bypass the solver.
The GitHub repository contains source only. To repeat the CPU training, supply the v0.5
weights and use a new output directory. To evaluate the ZIP directly, replace
`runs/factors6/best.pt` below with `arbor-core-v0.6.pt`.

```sh
python scripts/train_factors.py arbor-core-v0.5.pt runs/factors6
python scripts/score_factors.py runs/factors6/best.pt
python -m unittest discover -s tests
```

## Experiment

We continued v0.5 for 5,000 AdamW updates with batches of 24 sampled with replacement.
The 71,431 training rows include repetitions to give more weight to multiplication and
divisibility. Each divisor from 2 through 12 has balanced yes/no examples. We split
targets from 10 through 999 before sampling factor questions. Other tasks can reuse
those numbers. Each test pair appears twice with different wording. The test measures
new numbers in familiar templates. It does not measure open-ended math reasoning.
The offline solver passed all 440 prompts separately. Factor lists and pairs use code.

## Neural results

Step 4,500 had the lowest mixed validation loss (0.199365 vs 0.199370 at 5,000).
We used that checkpoint for greedy exact-match evaluation without the solver.

| Test | v0.5 | v0.6 |
|---|---:|---:|
| All factor prompts | 198/440 | 272/440 |
| Both wordings correct | 7/220 | 103/220 |
| Prior mixed set | 310/500 | 309/500 |
| Addition | 37/100 | 38/100 |
| Subtraction | 67/100 | 62/100 |
| Multiplication | 6/100 | 9/100 |
| Greater than | 100/100 | 100/100 |
| Both even | 100/100 | 100/100 |

The model got 37/40 correct for divisor 10, but only 17/40 each for 9 and 11.
Chance on balanced yes/no questions is 50%. Keep the solver enabled for calculations.
