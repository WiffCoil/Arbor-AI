"""Continue the v0.3 demo on a larger, disjoint, CPU-only instruction set."""

import argparse
from pathlib import Path
import sys
import random
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_curriculum import _pool, OPERATIONS, split_problems, render_example
from scripts.autotrain import atomic_save, model_payload
from spedicus.checkpoint import load_checkpoint

FACTS = [
    ("Hello", "Hello!"),
    ("Hi", "Hi!"),
    ("What is your name?", "Arbor AI."),
    ("Who are you?", "I am Arbor AI."),
    ("What are you?", "A local AI model."),
    ("Do you run locally?", "Yes."),
    ("Do you need credits?", "No."),
    ("What is your vocabulary size?", "256 bytes."),
    ("Can you browse?", "No."),
    ("What is your context size?", "64 bytes."),
    ("Can you make mistakes?", "Yes."),
    ("Do you learn from chats?", "No."),
    ("What tokenizer do you use?", "UTF-8 bytes."),
    ("Are you online?", "No."),
    ("What is a checkpoint?", "Saved weights."),
    ("How do you learn?", "By training on examples."),
]


def dataset():
    train, val = split_problems()
    excluded = {p.key for p in train + val}
    rng = random.Random(314)
    fresh, dev = [], []
    for op in OPERATIONS:
        pool = [p for p in _pool(op) if p.key not in excluded]
        rng.shuffle(pool)
        fresh.extend(pool[:100])
        dev.extend(pool[100:200])
        train.extend(pool[200:])
    return train, dev, fresh


def encode(rows):
    xs, ys = [], []
    for prompt, answer in rows:
        prefix = f"User: {prompt}\nAssistant:".encode()
        raw = prefix + f" {answer}\n".encode()
        assert len(raw) <= 65
        xs.append(list(raw[:-1]) + [0] * (65 - len(raw)))
        ys.append(
            [-100] * (len(prefix) - 1)
            + list(raw[len(prefix) :])
            + [-100] * (65 - len(raw))
        )
    return torch.tensor(xs), torch.tensor(ys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--steps", type=int, default=10000)
    args = parser.parse_args()
    out = args.directory
    out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(3)
    torch.manual_seed(314)
    model = load_checkpoint(args.model)
    assert model.config.block_size == 64
    train, dev, fresh = dataset()
    (out / "fresh.txt").write_text(
        "".join(render_example(p.prompt, p.answer) for p in fresh)
    )
    x, y = encode([(p.prompt, p.answer) for p in train] + FACTS * 120)
    vx, vy = encode([(p.prompt, p.answer) for p in dev])
    print(len(train), len(dev), len(fresh), x.shape, flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=0.0008)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(
        opt, args.steps, eta_min=0.00008
    )
    best = float("inf")
    for step in range(args.steps + 1):
        if step:
            model.train()
            i = torch.randint(len(x), (24,))
            width = int((y[i] != -100).nonzero()[:, 1].max()) + 1
            loss = model(x[i, :width], y[i, :width])[1]
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                model.parameters(), 1, error_if_nonfinite=True
            )
            opt.step()
            schedule.step()
        if step % 500 == 0 or step == args.steps:
            model.eval()
            with torch.no_grad():
                value = sum(
                    model(a, b)[1].item() * int((b != -100).sum())
                    for a, b in zip(vx.split(32), vy.split(32))
                ) / int((vy != -100).sum())
            print(step, value, flush=True)
            state = model_payload(model, step, min(best, value), {"parent": "v0.3"})
            if value < best:
                atomic_save(state, out / "best.pt")
                best = value
            atomic_save(state, out / "latest.pt")
            if (out / "STOP").exists():
                break


if __name__ == "__main__":
    main()
