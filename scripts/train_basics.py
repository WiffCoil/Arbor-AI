"""Continue the v0.4 demo on a larger, disjoint, CPU-only instruction set."""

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


def extra_rows():
    rows = []
    for a in range(100):
        for b in range(1, 11):
            rows.append((f"What is {a*b} / {b}?", str(a)))
        for prop, flag in [("odd", a % 2), ("even", a % 2 == 0)]:
            rows.append((f"Is {a} {prop}?", "Yes." if flag else "No."))
    for a in (True, False):
        for b in (True, False):
            for op, flag in [("and", a and b), ("or", a or b), ("xor", a != b)]:
                rows.extend([(f"{a} {op} {b}", str(flag))] * 30)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--steps", type=int, default=4500)
    args = parser.parse_args()
    out = args.directory
    out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(3)
    torch.manual_seed(508)
    model = load_checkpoint(args.model)
    assert model.config.block_size == 64
    train, dev, fresh = dataset()
    (out / "fresh.txt").write_text(
        "".join(render_example(p.prompt, p.answer) for p in fresh)
    )
    x, y = encode(
        [(p.prompt, p.answer) for p in train] + FACTS * 100 + extra_rows() * 2
    )
    vx, vy = encode([(p.prompt, p.answer) for p in dev])
    print(len(train), len(dev), len(fresh), x.shape, flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=0.00035)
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
            state = model_payload(model, step, min(best, value), {"parent": "v0.4"})
            if value < best:
                atomic_save(state, out / "best.pt")
                best = value
            atomic_save(state, out / "latest.pt")
            if (out / "STOP").exists():
                break


if __name__ == "__main__":
    main()
