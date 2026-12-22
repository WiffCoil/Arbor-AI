"""Arbor AI. The standalone math and logic engine needs only Python."""

from .tokenizer import ByteTokenizer

__all__ = ["ArborConfig", "ArborLM", "ByteTokenizer"]


def __getattr__(name):
    if name in ("ArborConfig", "ArborLM"):
        from .model import ArborConfig, ArborLM

        return {"ArborConfig": ArborConfig, "ArborLM": ArborLM}[name]
    raise AttributeError(name)
