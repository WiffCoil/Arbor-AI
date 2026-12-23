"""Shared offline local chat generation."""
import torch
from .basics import solve
from .tokenizer import ByteTokenizer
from .checkpoint import load_checkpoint


class LocalChat:
    def __init__(self, checkpoint, device="auto", abliteration=None, strength=1.0):
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.model = load_checkpoint(checkpoint, device)
        self.tokenizer = ByteTokenizer()
        if abliteration:
            ckpt = torch.load(abliteration, map_location="cpu", weights_only=True)
            self.model.set_abliteration(int(ckpt["layer"]), ckpt["direction"], strength)

    def reply(self, text, history=None, max_new_tokens=120, temperature=0.85):
        if not text.strip():
            return ""
        answer = solve(text)
        if answer is not None:
            return "[Local solver] " + answer
        history = history or []
        conversation = ""
        for user, assistant in history[-4:]:
            conversation += f"User: {user}\nAssistant: {assistant}\n"
        conversation += f"User: {text}\nAssistant:"
        context = self.tokenizer.encode(conversation)
        context = context[-self.model.config.block_size:]
        idx = torch.tensor([context], dtype=torch.long, device=self.device)
        result = self.model.generate(idx, max_new_tokens=max_new_tokens,
                                     temperature=temperature)
        response = bytes(result[0, len(context):].tolist())
        for marker in (b"\nUser:", b"\nAssistant:"):
            response = response.split(marker, 1)[0]
        return response.decode("utf-8", errors="replace").strip()
