"""Check greedy free-form answers on fresh problems and memorized facts."""

import argparse
import json
from pathlib import Path
import sys
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.extend_core import dataset, FACTS, OPERATIONS
from scripts.evaluate_curriculum import greedy_answer
from spedicus.checkpoint import load_checkpoint


def score(path):
    model = load_checkpoint(path)
    fresh = dataset()[2]
    result = {op: 0 for op in OPERATIONS}
    for p in fresh:
        result[p.operation] += int(greedy_answer(model, p.prompt) == p.answer)
    return dict(
        correct=sum(result.values()),
        total=len(fresh),
        by_operation=result,
        memorized=sum(greedy_answer(model, q) == a for q, a in FACTS),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    args = parser.parse_args()
    torch.set_num_threads(1)
    print(json.dumps(score(args.model)))
