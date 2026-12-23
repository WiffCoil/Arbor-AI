"""Build a bounded, deterministic offline toy curriculum for Spedicus AI.

Self-knowledge is hand-authored from the repository's implemented behavior.
Math/logic answers are calculated, not sampled from a model. Holdout tasks
use disjoint problem keys (including reversed commutative operands).
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations_with_replacement, product
import json
from pathlib import Path
import random

VERSION = 1
DEFAULT_SEED = 42
DEFAULT_TRAIN = 2048
DEFAULT_VALIDATION = 256
MAX_PROBLEMS = 20_000
OPERATIONS = ("add", "subtract", "multiply", "greater", "both_even")

# These facts describe the actual implementation, not claimed capabilities.
# Architecture dimensions, training status, and hardware are intentionally
# omitted: those can vary from checkpoint to checkpoint or computer to computer.
SELF_KNOWLEDGE = (
    ("What is your name?", "My name is Arbor AI."),
    ("What kind of model are you?", "I am a local decoder-only transformer."),
    ("What do language models predict?", "They predict the next token from previous tokens."),
    ("What tokenizer does Arbor use?", "Arbor uses a UTF-8 byte tokenizer with 256 token IDs."),
    ("What is your vocabulary size?", "256 byte tokens."),
    ("How is your context measured?", "By UTF-8 bytes, not words."),
    ("Do you need a paid API to run?", "No. Arbor generates text on the local computer."),
    ("Do you need credits to generate text?", "No. Local inference uses local hardware, not credits."),
    ("Do you automatically learn from chatting?", "No. Chatting alone does not update the model weights."),
    ("How do your weights learn?", "A training program adjusts them to reduce prediction loss."),
    ("Can you guarantee that an answer is correct?", "No. I can make mistakes and invent facts."),
    ("Can Arbor browse the web?", "The built-in chat has no web browsing tool."),
    ("Can Arbor train on its own output?", "A trainer needs checked data. Unverified output is not a teacher."),
    ("Who controls local training?", "The user controls the local training program and data."),
    ("What is a checkpoint?", "A saved model configuration and learned weights."),
    ("What does validation measure?", "Performance on data not used for training."),
    ("What is overfitting?", "Learning training patterns that do not generalize to new data."),
    ("Can loss alone prove reasoning skill?", "No. Lower prediction loss alone cannot prove reasoning."),
    ("Does the demo corpus make you an expert?", "No. A tiny corpus cannot teach broad expertise."),
    ("How can training be paused?", "The training process can be stopped and saved checkpoints reused."),
)


@dataclass(frozen=True)
class Problem:
    operation: str
    a: int
    b: int

    @property
    def key(self) -> tuple[str, int, int]:
        if self.operation in ("add", "multiply", "both_even"):
            return (self.operation, min(self.a, self.b), max(self.a, self.b))
        return (self.operation, self.a, self.b)

    @property
    def answer(self) -> str:
        if self.operation == "add":
            return str(self.a + self.b)
        if self.operation == "subtract":
            return str(self.a - self.b)
        if self.operation == "multiply":
            return str(self.a * self.b)
        if self.operation == "greater":
            return "Yes." if self.a > self.b else "No."
        if self.operation == "both_even":
            return "Yes." if self.a % 2 == 0 and self.b % 2 == 0 else "No."
        raise ValueError(f"Unknown operation {self.operation}")

    @property
    def prompt(self) -> str:
        if self.operation == "add":
            return f"What is {self.a} + {self.b}?"
        if self.operation == "subtract":
            return f"What is {self.a} - {self.b}?"
        if self.operation == "multiply":
            return f"What is {self.a} * {self.b}?"
        if self.operation == "greater":
            return f"Is {self.a} greater than {self.b}?"
        if self.operation == "both_even":
            return f"Are both {self.a} and {self.b} even?"
        raise ValueError(f"Unknown operation {self.operation}")


def _pool(operation: str) -> list[Problem]:
    operands = range(100)
    pairs = (
        combinations_with_replacement(operands, 2)
        if operation in ("add", "multiply", "both_even")
        else product(operands, repeat=2)
    )
    return [Problem(operation, a, b) for a, b in pairs]


def _quota(total: int, offset: int) -> int:
    base, remainder = divmod(total, len(OPERATIONS))
    return base + (offset < remainder)


def split_problems(
    train_count: int = DEFAULT_TRAIN,
    validation_count: int = DEFAULT_VALIDATION,
    seed: int = DEFAULT_SEED,
) -> tuple[list[Problem], list[Problem]]:
    """Create disjoint canonical problem instances with balanced operations."""
    if train_count < len(OPERATIONS) or validation_count < len(OPERATIONS):
        raise ValueError(f"Each split needs at least {len(OPERATIONS)} problems")
    if train_count + validation_count > MAX_PROBLEMS:
        raise ValueError(f"Combined problem count exceeds the {MAX_PROBLEMS} limit")

    rng = random.Random(seed)
    training: list[Problem] = []
    validation: list[Problem] = []
    for i, operation in enumerate(OPERATIONS):
        pool = _pool(operation)
        rng.shuffle(pool)
        n_train, n_validation = _quota(train_count, i), _quota(validation_count, i)
        if n_train + n_validation > len(pool):
            raise ValueError(f"Not enough unique problems in {operation}")
        training.extend(pool[:n_train])
        validation.extend(pool[n_train : n_train + n_validation])
    rng.shuffle(training)
    rng.shuffle(validation)
    return training, validation


def render_example(prompt: str, answer: str) -> str:
    return f"User: {prompt}\nAssistant: {answer}\n\n"


def _render(problems: list[Problem]) -> list[str]:
    return [render_example(p.prompt, p.answer) for p in problems]


def build(
    output_dir: Path,
    seed: int = DEFAULT_SEED,
    train_count: int = DEFAULT_TRAIN,
    validation_count: int = DEFAULT_VALIDATION,
) -> dict:
    training, validation = split_problems(train_count, validation_count, seed)
    training_keys = {p.key for p in training}
    validation_keys = {p.key for p in validation}
    if training_keys & validation_keys:
        raise RuntimeError("Problem splits overlap")

    train_records = _render(training)
    train_records.extend(render_example(prompt, answer) for prompt, answer in SELF_KNOWLEDGE)
    random.Random(seed + 1).shuffle(train_records)
    validation_records = _render(validation)
    train_bytes = "".join(train_records).encode("utf-8")
    validation_bytes = "".join(validation_records).encode("utf-8")

    manifest = {
        "format_version": VERSION,
        "generator": "scripts/build_curriculum.py",
        "seed": seed,
        "license": "Generated by this MIT-licensed repository; no external datasets.",
        "provenance": {
            "self_knowledge": "Hand-written facts from Spedicus's implemented behavior; training only.",
            "problems": "Deterministic integer arithmetic and logic evaluated by Python.",
            "external_sources": [],
            "model_generated_answers": False,
        },
        "heldout_policy": (
            "Disjoint (operation, operands) keys; commutative operands canonicalized. "
            "Self-knowledge examples are training only. Heldout loss tests the synthetic "
            "arithmetic/logic distribution, not broad knowledge, correctness or general reasoning."
        ),
        "limitations": [
            "This narrow toy corpus cannot produce a general-purpose language model.",
            "Train/validation share task templates and operand ranges by design.",
            "Accurate training labels do not guarantee accurate generated answers.",
        ],
        "splits": {
            "train.txt": {
                "problems": len(training),
                "self_knowledge": len(SELF_KNOWLEDGE),
                "examples": len(train_records),
                "operation_counts": dict(sorted(Counter(p.operation for p in training).items())),
                "bytes": len(train_bytes),
                "sha256": sha256(train_bytes).hexdigest(),
            },
            "validation.txt": {
                "problems": len(validation),
                "self_knowledge": 0,
                "examples": len(validation_records),
                "operation_counts": dict(sorted(Counter(p.operation for p in validation).items())),
                "bytes": len(validation_bytes),
                "sha256": sha256(validation_bytes).hexdigest(),
            },
        },
    }
    manifest_bytes = (
        json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")

    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True, parents=True)
    outputs = {
        output_dir / "train.txt": train_bytes,
        output_dir / "validation.txt": validation_bytes,
        output_dir / "manifest.json": manifest_bytes,
    }
    occupied = [path for path in outputs if path.exists() or path.is_symlink()]
    if occupied:
        raise FileExistsError(f"Will not overwrite existing curriculum file: {occupied[0]}")

    # Exclusive creation prevents races from overwriting an existing dataset.
    created: list[Path] = []
    try:
        for path, payload in outputs.items():
            with path.open("xb") as file:
                created.append(path)
                file.write(payload)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("data/curriculum"))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--train-problems", type=int, default=DEFAULT_TRAIN)
    parser.add_argument("--validation-problems", type=int, default=DEFAULT_VALIDATION)
    args = parser.parse_args()
    try:
        manifest = build(args.output_dir, args.seed, args.train_problems, args.validation_problems)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"Offline curriculum written to {args.output_dir.resolve()}")
    for filename, split in manifest["splits"].items():
        print(f"{filename}: {split['examples']} examples, {split['bytes']} bytes")
    print("Synthetic demo only; this is not broad pretraining data or model self-improvement.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
