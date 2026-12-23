"""Train a new Spedicus LM from random weights on a local UTF-8 .txt corpus."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import torch
from spedicus import SpedicusConfig, SpedicusLM, ByteTokenizer
from spedicus.checkpoint import save_checkpoint


def run(args):
    torch.manual_seed(args.seed)
    device = args.device if args.device != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
    cfg = SpedicusConfig(block_size=args.context, n_layer=args.layers,
                      n_head=args.heads, n_embd=args.dim)
    text = Path(args.data).read_text(encoding="utf-8")
    encoded = ByteTokenizer().encode(text)
    if len(encoded) <= cfg.block_size + 1:
        raise ValueError(f"Corpus needs > {cfg.block_size+1} UTF-8 bytes; got {len(encoded)}")
    data = torch.tensor(encoded, dtype=torch.long)
    cut = int(0.9 * len(data))
    train_data = data[:cut]
    val_data = data[cut:] if len(data) - cut > cfg.block_size + 1 else train_data
    model = SpedicusLM(cfg).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.1)
    print(f"Training from random initialization: {sum(p.numel() for p in model.parameters()):,} parameters, {device=}", flush=True)

    def batch(source):
        if len(source) <= cfg.block_size:
            raise ValueError("Corpus split smaller than context window")
        starts = torch.randint(0, len(source) - cfg.block_size, (args.batch_size,))
        x = torch.stack([source[i:i+cfg.block_size] for i in starts]).to(device)
        y = torch.stack([source[i+1:i+cfg.block_size+1] for i in starts]).to(device)
        return x, y

    for step in range(1, args.steps + 1):
        model.train()
        x, y = batch(train_data)
        _, loss, _ = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % args.log_every == 0 or step == args.steps:
            model.eval()
            with torch.no_grad():
                vx, vy = batch(val_data)
                _, vloss, _ = model(vx, vy)
            print(f"step {step}/{args.steps} train_loss={loss.item():.3f} eval_loss={vloss.item():.3f}", flush=True)
    save_checkpoint(args.output, model, extra={"pretrain_steps": args.steps,
                                                "training_bytes": len(data)})
    print(f"Saved checkpoint: {args.output}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/demo.txt")
    p.add_argument("--output", default="checkpoints/arbor.pt")
    p.add_argument("--steps", type=int, default=200)
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--context", type=int, default=128)
    p.add_argument("--layers", type=int, default=2)
    p.add_argument("--heads", type=int, default=4)
    p.add_argument("--dim", type=int, default=128)
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--log-every", type=int, default=50)
    run(p.parse_args())
