"""Checkpoint IO. Only load files you trust; they contain PyTorch tensors."""
from dataclasses import asdict
from pathlib import Path
import torch
from .model import SpedicusLM, SpedicusConfig


def save_checkpoint(path, model, *, extra=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "config": asdict(model.config),
        "model_state": model.state_dict(),
        "tokenizer": "utf8-bytes-256",
        "extra": extra or {},
    }, path)


def load_checkpoint(path, device="cpu"):
    ckpt = torch.load(path, map_location="cpu", weights_only=True)
    if ckpt.get("tokenizer") != "utf8-bytes-256":
        raise ValueError("Unsupported tokenizer format")
    model = SpedicusLM(SpedicusConfig(**ckpt["config"]))
    model.load_state_dict(ckpt["model_state"])
    model.to(device).eval()
    return model
