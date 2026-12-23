"""Local interactive terminal chat, without a network connection or API key."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spedicus.inference import LocalChat

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="checkpoints/arbor-chat.pt")
    p.add_argument("--abliteration", default=None, help="Optional measured refusal-direction .pt file")
    p.add_argument("--strength", type=float, default=1.0)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--max-tokens", type=int, default=120)
    args = p.parse_args()
    session = LocalChat(args.model, args.device, args.abliteration, args.strength)
    history = []
    print("Spedicus AI local chat (type /quit to exit). No API requests are made.")
    while True:
        try:
            prompt = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if prompt.lower() in ("/quit", "/exit"):
            break
        if not prompt:
            continue
        reply = session.reply(prompt, history, max_new_tokens=args.max_tokens)
        print("Spedicus>", reply)
        history.append((prompt, reply))
