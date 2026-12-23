"""Spedicus AI. The standalone math and logic engine needs only Python."""

from .tokenizer import ByteTokenizer

__all__ = ["SpedicusConfig", "SpedicusLM", "ByteTokenizer"]


def __getattr__(name):
    if name in ("SpedicusConfig", "SpedicusLM"):
        from .model import SpedicusConfig, SpedicusLM

        return {"SpedicusConfig": SpedicusConfig, "SpedicusLM": SpedicusLM}[name]
    raise AttributeError(name)
