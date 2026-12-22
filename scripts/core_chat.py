"""Single-turn CPU chat using the same greedy decoder as evaluation."""

import argparse
import sys
from pathlib import Path
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.evaluate_curriculum import greedy_answer
from arbor.basics import solve
from arbor.checkpoint import load_checkpoint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="arbor-core-v0.5.pt")
    parser.add_argument("--neural-only", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(2)
    model = load_checkpoint(args.model)
    print("Arbor Core | experimental single-turn model | /quit to exit")
    print("Try: What is your name?  or  Is 42 greater than 17?")
    while True:
        try:
            prompt = input("You> ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if prompt.lower() == "/quit":
            break
        if not prompt:
            continue
        if not args.neural_only:
            result = solve(prompt)
            if result is not None:
                print("Local solver>", result)
                continue
        if len(f"User: {prompt}\nAssistant:".encode()) > model.config.block_size:
            print("Please shorten the question to fit the model's context.")
            continue
        answer = greedy_answer(model, prompt)
        print(
            "Neural model (experimental)>",
            "".join(c for c in answer if c.isprintable()) or "[empty reply]",
        )


if __name__ == "__main__":
    main()
