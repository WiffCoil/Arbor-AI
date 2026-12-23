"""Continue v0.5 on balanced elementary divisibility questions and multiplication."""

import argparse
from pathlib import Path
import sys
import random
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.extend_core import FACTS, encode, dataset
from scripts.build_curriculum import render_example
from scripts.autotrain import atomic_save, model_payload
from spedicus.checkpoint import load_checkpoint


from scripts.train_basics import extra_rows


def factor_rows():
    rng = random.Random(601)
    train, dev, test = [], [], []
    numbers = list(range(10, 1000))
    rng.shuffle(numbers)
    for group, values in [
        (test, numbers[:240]),
        (dev, numbers[240:480]),
        (train, numbers[480:]),
    ]:
        for d in range(2, 13):
            yes = [n for n in values if n % d == 0]
            no = [n for n in values if n % d]
            count = min(len(yes), len(no), 10 if group is not train else 200)
            for label, items in [("Yes.", yes), ("No.", no)]:
                for n in rng.sample(items, count):
                    for prompt in [
                        f"Is {d} a factor of {n}?",
                        f"Is {n} divisible by {d}?",
                    ]:
                        group.append((prompt, label))
    return train, dev, test


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--steps", type=int, default=5000)
    args = parser.parse_args()
    out = args.directory
    out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(3)
    torch.manual_seed(601)
    model = load_checkpoint(args.model)
    assert model.config.block_size == 64
    train, dev, fresh = dataset()
    (out / "fresh.txt").write_text(
        "".join(render_example(p.prompt, p.answer) for p in fresh)
    )
    practice, validation, _ = factor_rows()
    products = [(p.prompt, p.answer) for p in train if p.operation == "multiply"]
    x, y = encode(
        [(p.prompt, p.answer) for p in train]
        + FACTS * 100
        + extra_rows()
        + products * 3
        + practice * 5
    )
    vx, vy = encode([(p.prompt, p.answer) for p in dev] + validation)
    print(len(train), len(dev), len(fresh), x.shape, flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=0.00024)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(
        opt, args.steps, eta_min=0.00003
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
        if step % 250 == 0 or step == args.steps:
            model.eval()
            with torch.no_grad():
                value = sum(
                    model(a, b)[1].item() * int((b != -100).sum())
                    for a, b in zip(vx.split(32), vy.split(32))
                ) / int((vy != -100).sum())
            print(step, value, flush=True)
            state = model_payload(model, step, min(best, value), {"parent": "v0.5"})
            if value < best:
                atomic_save(state, out / "best.pt")
                best = value
            atomic_save(state, out / "latest.pt")
            if (out / "STOP").exists():
                break


if __name__ == "__main__":
    main()
