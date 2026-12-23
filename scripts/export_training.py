"""Turn the answers you marked as good into training examples.

Reads ~/.spedicus/feedback.jsonl and writes one conversation per line in the
"messages" format that common fine-tuning tools read. Nothing leaves this computer.
"""
import argparse
import json
import sys
from pathlib import Path

ENOUGH = 200


def examples(lines):
    """Good conversations, without repeats, broken lines, or any conversation that
    goes on from an answer the user marked as wrong."""
    good, bad = {}, []
    for line in lines:
        try:
            entry = json.loads(line)
            messages = [{k: v for k, v in m.items() if k != "thinking"} for m in entry["messages"]]
            if messages[0]["role"] != "user" or messages[-1]["role"] != "assistant":
                continue
            if entry["good"]:
                good[json.dumps(messages, sort_keys=True)] = messages
            else:
                bad.append(messages)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            continue
    for messages in good.values():
        if not any(messages[:len(b)] == b for b in bad):
            yield {"messages": messages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path.home() / ".spedicus/feedback.jsonl")
    parser.add_argument("--output", type=Path, default=Path("training-examples.jsonl"))
    args = parser.parse_args()
    if not args.input.exists():
        sys.exit("No feedback yet. Use the \"Good answer\" button in the chat first.")
    with open(args.input, encoding="utf-8") as f:
        found = list(examples(f))
    with open(args.output, "w", encoding="utf-8") as f:
        for example in found:
            f.write(json.dumps(example, ensure_ascii=False) + "\n")
    print(f"Wrote {len(found)} examples to {args.output}. "
          "Look through them first: they can contain text from your files.")
    if len(found) < ENOUGH:
        print(f"Aim for at least {ENOUGH} before training. See docs/LEARNING.md.")


if __name__ == "__main__":
    main()
