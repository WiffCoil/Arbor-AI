"""Optional supervised chat-format fine-tuning with your own local JSONL examples."""
import argparse
import json
import random
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
import torch.nn.functional as F
from spedicus import ByteTokenizer
from spedicus.checkpoint import load_checkpoint, save_checkpoint


def run(args):
    torch.manual_seed(args.seed)
    random.seed(args.seed)
    device = "cuda" if args.device == "auto" and torch.cuda.is_available() else ("cpu" if args.device == "auto" else args.device)
    model = load_checkpoint(args.input, device)
    tok = ByteTokenizer()
    examples = []
    with open(args.examples, "r", encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            d = json.loads(line)
            prefix = tok.encode(f"User: {d['prompt']}\nAssistant:")
            answer = tok.encode(f" {d['response']}\n")
            full = prefix + answer
            if len(full) > model.config.block_size + 1:
                print(f"Skipping line {n}: example exceeds context length")
                continue
            if not answer:
                continue
            x = full[:-1]
            y = full[1:]
            # Predict only tokens in assistant answer, not user prompts.
            labels = [-100] * (len(prefix) - 1) + y[len(prefix) - 1:]
            examples.append((x, labels))
    if not examples:
        raise ValueError("No usable chat examples; increase model context or shorten examples")
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    block = model.config.block_size
    for step in range(1, args.steps + 1):
        items = random.choices(examples, k=args.batch_size)
        x = torch.tensor([a + [0] * (block - len(a)) for a, _ in items], dtype=torch.long, device=device)
        y = torch.tensor([b + [-100] * (block - len(b)) for _, b in items], dtype=torch.long, device=device)
        model.train()
        _, loss, _ = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % args.log_every == 0 or step == args.steps:
            print(f"step {step}/{args.steps} chat_loss={loss.item():.3f}", flush=True)
    save_checkpoint(args.output, model, extra={"chat_examples": len(examples)})
    print(f"Saved: {args.output}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="checkpoints/arbor.pt")
    p.add_argument("--output", default="checkpoints/arbor-chat.pt")
    p.add_argument("--examples", default="data/chat_examples.jsonl")
    p.add_argument("--steps", type=int, default=150)
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--log-every", type=int, default=50)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    run(p.parse_args())
