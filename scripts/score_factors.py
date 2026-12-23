"""Score the neural checkpoint directly, without calling any answer solver."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.train_factors import factor_rows
from scripts.score_core import score
from scripts.evaluate_curriculum import greedy_answer
from spedicus.checkpoint import load_checkpoint


def evaluate(path):
    torch.set_num_threads(1)
    model = load_checkpoint(path)
    rows = factor_rows()[2]
    totals, correct = Counter(), Counter()
    paired = 0
    for i, (prompt, answer) in enumerate(rows):
        form = "factor" if "factor" in prompt else "divisible"
        d = re.findall(r"\d+", prompt)[i % 2]
        hit = greedy_answer(model, prompt) == answer
        for key in (form, d, "all", answer):
            totals[key] += 1
            correct[key] += int(hit)
        if i % 2 == 0:
            first = hit
        else:
            paired += int(first and hit)
    return {
        "by_group": {k: [correct[k], v] for k, v in totals.items()},
        "both_phrasings": [paired, len(rows) // 2],
        "legacy": score(path),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    print(json.dumps(evaluate(parser.parse_args().model), indent=2))
