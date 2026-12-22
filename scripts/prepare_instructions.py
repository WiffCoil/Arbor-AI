"""Convert the approved offline curriculum's training split to JSONL.

Held-out questions are checked for exact-prompt overlap; no validation examples
are copied into the output. This is formatting, not new data generation.
"""
from pathlib import Path
import argparse
import json


def read_examples(path: Path):
    if path.stat().st_size > 4 * 1024**2:
        raise ValueError("Input must not exceed 4 MiB")
    records = []
    for block in path.read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.splitlines()
        if len(lines) != 2 or not lines[0].startswith("User: ") or not lines[1].startswith("Assistant: "):
            raise ValueError("Expected blank-line-separated User/Assistant pairs")
        prompt, response = lines[0][6:], lines[1][11:]
        if not prompt.strip() or not response.strip():
            raise ValueError("Empty prompt or response")
        records.append({"prompt": prompt, "response": response})
    keys = [record["prompt"] for record in records]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate prompt")
    return records


def prepare(train: Path, validation: Path, output: Path):
    if output.resolve() in (train.resolve(), validation.resolve()):
        raise ValueError("Output must be separate from input files")
    train_rows, val_rows = read_examples(train), read_examples(validation)
    if {r["prompt"] for r in train_rows} & {r["prompt"] for r in val_rows}:
        raise ValueError("Training and held-out prompts overlap")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as f:
        for row in train_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(train_rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=Path, default=Path("data/curriculum/train.txt"))
    parser.add_argument("--validation", type=Path, default=Path("data/curriculum/validation.txt"))
    parser.add_argument("--output", type=Path, default=Path("runs/instructions/train.jsonl"))
    args = parser.parse_args()
    print(f"Wrote {prepare(args.train, args.validation, args.output)} training pairs to {args.output}")


if __name__ == "__main__":
    main()
