"""A compact GPT-style model implemented without pretrained weights.

Python and PyTorch implement the tensor operations; the network weights,
architecture definition and tokenizer are part of this repository.
"""
from __future__ import annotations
from dataclasses import dataclass
import torch
import torch.nn as nn
import torch.nn.functional as F


@dataclass(frozen=True)
class SpedicusConfig:
    vocab_size: int = 256
    block_size: int = 128
    n_layer: int = 2
    n_head: int = 4
    n_embd: int = 128
    dropout: float = 0.0

    def __post_init__(self):
        if self.n_embd % self.n_head != 0:
            raise ValueError("n_embd must be divisible by n_head")
        if min(self.vocab_size, self.block_size, self.n_layer, self.n_head, self.n_embd) <= 0:
            raise ValueError("model dimensions must be positive")


class RMSNorm(nn.Module):
    def __init__(self, channels: int):
        super().__init__()
        self.weight = nn.Parameter(torch.ones(channels))

    def forward(self, x):
        return F.rms_norm(x, (x.shape[-1],), self.weight)


class CausalSelfAttention(nn.Module):
    def __init__(self, cfg: SpedicusConfig):
        super().__init__()
        self.n_head = cfg.n_head
        self.head_dim = cfg.n_embd // cfg.n_head
        self.dropout = cfg.dropout
        self.qkv = nn.Linear(cfg.n_embd, 3 * cfg.n_embd, bias=False)
        self.proj = nn.Linear(cfg.n_embd, cfg.n_embd, bias=False)

    def forward(self, x):
        b, t, c = x.shape
        q, k, v = self.qkv(x).split(c, dim=2)
        def heads(z):
            return z.view(b, t, self.n_head, self.head_dim).transpose(1, 2)
        q, k, v = heads(q), heads(k), heads(v)
        out = F.scaled_dot_product_attention(
            q, k, v,
            attn_mask=None,
            dropout_p=self.dropout if self.training else 0.0,
            is_causal=True,
        )
        return self.proj(out.transpose(1, 2).contiguous().view(b, t, c))


class FeedForward(nn.Module):
    def __init__(self, cfg: SpedicusConfig):
        super().__init__()
        hidden = 4 * cfg.n_embd
        self.up_gate = nn.Linear(cfg.n_embd, 2 * hidden, bias=False)
        self.down = nn.Linear(hidden, cfg.n_embd, bias=False)

    def forward(self, x):
        gate, up = self.up_gate(x).chunk(2, dim=-1)
        return self.down(F.silu(gate) * up)


class Block(nn.Module):
    def __init__(self, cfg: SpedicusConfig):
        super().__init__()
        self.ln1 = RMSNorm(cfg.n_embd)
        self.attn = CausalSelfAttention(cfg)
        self.ln2 = RMSNorm(cfg.n_embd)
        self.ff = FeedForward(cfg)

    def forward(self, x):
        x = x + self.attn(self.ln1(x))
        return x + self.ff(self.ln2(x))


class SpedicusLM(nn.Module):
    def __init__(self, cfg: SpedicusConfig):
        super().__init__()
        self.config = cfg
        self.token_embedding = nn.Embedding(cfg.vocab_size, cfg.n_embd)
        self.position_embedding = nn.Embedding(cfg.block_size, cfg.n_embd)
        self.layers = nn.ModuleList([Block(cfg) for _ in range(cfg.n_layer)])
        self.final_norm = RMSNorm(cfg.n_embd)
        self.lm_head = nn.Linear(cfg.n_embd, cfg.vocab_size, bias=False)
        self.lm_head.weight = self.token_embedding.weight
        self._ablations: dict[int, tuple[torch.Tensor, float]] = {}
        self.apply(self._init_weights)

    @staticmethod
    def _init_weights(module):
        if isinstance(module, (nn.Linear, nn.Embedding)):
            nn.init.normal_(module.weight, mean=0.0, std=0.02)

    def set_abliteration(self, layer: int, direction: torch.Tensor, strength: float = 1.0):
        """Suppress a measured residual-stream direction after one layer.

        This is an optional *inference-time* research intervention, not a
        guarantee of removing refusals. An unaligned scratch model has no
        established refusal direction to remove.
        """
        if not (0 <= layer < len(self.layers)):
            raise ValueError("invalid layer")
        if direction.ndim != 1 or direction.numel() != self.config.n_embd:
            raise ValueError("direction must have shape (n_embd,)")
        if not (0 <= strength <= 2):
            raise ValueError("strength must be between 0 and 2")
        direction = direction.detach().to(dtype=torch.float32)
        norm = direction.norm()
        if not torch.isfinite(norm) or norm.item() < 1e-8:
            raise ValueError("refusal direction must be finite and nonzero")
        self._ablations[layer] = (direction / norm, float(strength))

    def clear_abliteration(self):
        self._ablations.clear()

    def forward(self, idx, targets=None, return_hidden=False):
        if idx.ndim != 2:
            raise ValueError("input token IDs must have shape (batch, time)")
        b, t = idx.shape
        if t > self.config.block_size:
            raise ValueError("sequence exceeds context window")
        positions = torch.arange(t, device=idx.device)
        x = self.token_embedding(idx) + self.position_embedding(positions)[None, :, :]
        hidden = []
        for layer_number, layer in enumerate(self.layers):
            x = layer(x)
            if layer_number in self._ablations:
                direction, strength = self._ablations[layer_number]
                d = direction.to(device=x.device, dtype=x.dtype)
                x = x - strength * (x * d).sum(dim=-1, keepdim=True) * d
            if return_hidden:
                hidden.append(x)
        logits = self.lm_head(self.final_norm(x))
        loss = None
        if targets is not None:
            loss = F.cross_entropy(logits.reshape(-1, logits.size(-1)),
                                   targets.reshape(-1), ignore_index=-100)
        return logits, loss, hidden if return_hidden else None

    @torch.no_grad()
    def generate(self, idx, max_new_tokens=120, temperature=0.9, top_k=40):
        if idx.shape[1] < 1:
            raise ValueError("nonempty prompt required")
        if temperature <= 0:
            raise ValueError("temperature must be positive")
        self.eval()
        for _ in range(max_new_tokens):
            logits, _, _ = self(idx[:, -self.config.block_size:])
            logits = logits[:, -1, :] / temperature
            if top_k:
                k = min(top_k, logits.shape[-1])
                floor = torch.topk(logits, k).values[:, [-1]]
                logits = logits.masked_fill(logits < floor, float("-inf"))
            probs = F.softmax(logits, dim=-1)
            next_token = torch.multinomial(probs, 1)
            idx = torch.cat((idx, next_token), dim=1)
        return idx
