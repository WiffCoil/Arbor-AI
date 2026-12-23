"""Evaluate generated answers against an explicit held-out local curriculum.

Greedy generation, not teacher forcing. A small exact-match score is only a toy
arithmetic/logic benchmark, not a claim of general language competence.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
from spedicus import ByteTokenizer
from spedicus.checkpoint import load_checkpoint


def read_examples(path):
    examples = []
    if Path(path).stat().st_size > 4 * 1024**2:
        raise ValueError("Curriculum benchmark files must be under 4 MiB")
    for block in Path(path).read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.splitlines()
        if len(lines) != 2 or not lines[0].startswith("User: ") or not lines[1].startswith("Assistant: "):
            raise ValueError("Expected blank-line-separated User/Assistant examples")
        examples.append((lines[0][6:], lines[1][11:]))
    return examples


@torch.inference_mode()
def greedy_answer(model, prompt, max_new_bytes=32):
    tokenizer = ByteTokenizer()
    tokens = tokenizer.encode(f"User: {prompt}\nAssistant:")
    idx = torch.tensor([tokens[-model.config.block_size:]], dtype=torch.long)
    generated = []
    for _ in range(max_new_bytes):
        logits, _, _ = model(idx[:, -model.config.block_size:])
        next_id = int(logits[0, -1].argmax().item())
        if next_id == 10:
            break
        generated.append(next_id)
        idx = torch.cat((idx, torch.tensor([[next_id]], dtype=torch.long)), dim=1)
    return tokenizer.decode(generated).strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", required=True)
    p.add_argument("--validation", default="data/curriculum/validation.txt")
    p.add_argument("--limit", type=int, default=32)
    p.add_argument("--threads", type=int, default=2)
    args = p.parse_args()
    if not 1 <= args.limit <= 256 or not 1 <= args.threads <= 8:
        p.error("limit must be 1..256 and threads 1..8")
    torch.set_num_threads(args.threads)
    model = load_checkpoint(args.model, "cpu")
    examples = read_examples(args.validation)[:args.limit]
    results = []
    for prompt, expected in examples:
        predicted = greedy_answer(model, prompt)
        results.append({"prompt": prompt, "expected": expected, "predicted": predicted,
                        "correct": predicted == expected})
    correct = sum(r["correct"] for r in results)
    print(json.dumps({"score": correct / len(results), "correct": correct,
                      "total": len(results), "examples": results}, indent=2))


if __name__ == "__main__":
    main()
