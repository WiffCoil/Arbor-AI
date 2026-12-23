"""Optional experimental refusal-direction estimate for an already trained model.

The model must first exhibit meaningful, learned refusal/compliance patterns.
This is a research approximation, not a validated or universally effective
abliteration method. Prompt lists should be user-supplied and locally stored.
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
from spedicus.checkpoint import load_checkpoint
from spedicus.tokenizer import ByteTokenizer


def mean_hidden(model, prompts, layer, device):
    tok = ByteTokenizer()
    vectors = []
    model.clear_abliteration()
    model.eval()
    with torch.no_grad():
        for line in Path(prompts).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ids = tok.encode(f"User: {line.strip()}\nAssistant:")[-model.config.block_size:]
            idx = torch.tensor([ids], dtype=torch.long, device=device)
            _, _, hidden = model(idx, return_hidden=True)
            vectors.append(hidden[layer][0, -1].detach().cpu().float())
    if len(vectors) < 2:
        raise ValueError(f"Need at least two nonempty prompts in {prompts}")
    return torch.stack(vectors).mean(0), len(vectors)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="checkpoints/arbor-chat.pt")
    p.add_argument("--refusal-prompts", required=True,
                   help="Text file: one prompt per line that the trained model normally refuses")
    p.add_argument("--normal-prompts", required=True,
                   help="Text file: one benign prompt per line the trained model answers")
    p.add_argument("--layer", type=int, default=0)
    p.add_argument("--output", default="checkpoints/refusal-direction.pt")
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    args = p.parse_args()
    device = args.device if args.device != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
    model = load_checkpoint(args.model, device)
    if not 0 <= args.layer < model.config.n_layer:
        raise ValueError("layer is out of range")
    refused, n_refused = mean_hidden(model, args.refusal_prompts, args.layer, device)
    normal, n_normal = mean_hidden(model, args.normal_prompts, args.layer, device)
    direction = refused - normal
    if direction.norm().item() < 1e-8:
        raise ValueError("No measurable direction found")
    direction = direction / direction.norm()
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    torch.save({"direction": direction, "layer": args.layer,
                "refusal_prompts": n_refused, "normal_prompts": n_normal}, args.output)
    print(f"Saved experimental direction to {args.output}")
    print("Compare model outputs with and without --abliteration; effectiveness is not guaranteed.")
