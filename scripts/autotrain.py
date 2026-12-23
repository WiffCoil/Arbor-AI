"""Bounded local pretraining with fixed holdout, restartable checkpoints and safeguards.

Never downloads data, launches subprocesses other than NVIDIA telemetry, or trains
on its own predictions. The operator supplies an explicitly approved UTF-8 corpus.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
from spedicus import SpedicusConfig, SpedicusLM


@dataclass(frozen=True)
class Profile:
    context: int
    layers: int
    heads: int
    dim: int
    batch_size: int
    accumulation: int
    device: str


PROFILES = {
    "gpu8": Profile(256, 4, 4, 256, 2, 4, "cuda"),
    "cpu-smoke": Profile(64, 2, 4, 64, 2, 1, "cpu"),
}
FORMAT = 1
GIB = 1024 ** 3
MIB = 1024 ** 2


class GracefulStop(Exception):
    """A boundary stop that allows a consistent checkpoint to be saved."""

    def __init__(self, message, *, failed=False):
        super().__init__(message)
        self.failed = failed


class Guard:
    def __init__(self, args, device, run_dir):
        self.deadline = time.monotonic() + args.max_hours * 3600
        self.stop_file = run_dir / "STOP"
        self.requested = False
        self.device = device
        self.limit = args.max_temp
        self.last_poll = -math.inf
        self.smi = None
        if device == "cuda":
            self.smi = shutil.which("nvidia-smi")
            if self.smi is None and os.name == "nt":
                root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
                candidates = [root / "System32" / "nvidia-smi.exe",
                              Path(os.environ.get("ProgramFiles", r"C:\Program Files")) /
                              "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe"]
                self.smi = next((str(p) for p in candidates if p.is_file()), None)

    def on_signal(self, *_):
        self.requested = True

    def check(self, *, force_poll=False):
        if self.requested:
            raise GracefulStop("Stop requested by signal")
        if self.stop_file.exists():
            raise GracefulStop(f"Stop requested by {self.stop_file}")
        if time.monotonic() >= self.deadline:
            raise GracefulStop("Wall-clock session budget reached")
        if self.device == "cuda" and (force_poll or time.monotonic() - self.last_poll >= 5):
            self._poll_gpu()
            self.last_poll = time.monotonic()
        # A telemetry call may itself consume several seconds.
        if time.monotonic() >= self.deadline:
            raise GracefulStop("Wall-clock session budget reached")

    def _poll_gpu(self):
        # Poll every physical NVIDIA GPU conservatively. This avoids incorrect
        # assumptions about CUDA_VISIBLE_DEVICES and nvidia-smi index mapping.
        if not self.smi:
            raise GracefulStop("NVIDIA temperature telemetry unavailable; GPU training halted", failed=True)
        try:
            result = subprocess.run(
                [self.smi, "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, timeout=4,
            )
            values = [float(line.strip()) for line in result.stdout.splitlines() if line.strip()]
            if not values or any(not math.isfinite(v) or v < 0 or v > 125 for v in values):
                raise ValueError("missing/invalid temperatures")
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            raise GracefulStop(f"NVIDIA temperature telemetry unavailable: {exc}", failed=True) from exc
        if max(values) >= self.limit:
            raise GracefulStop(f"GPU reported {max(values):g} C, at or above {self.limit:g} C limit")


class RunLock:
    """Prevent two processes from changing the same run directory."""

    def __init__(self, run_dir):
        self.path = run_dir / ".training.lock"

    def __enter__(self):
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as exc:
            raise RuntimeError(
                f"{self.path} already exists. If no training process is running, "
                "remove the stale lock manually."
            ) from exc
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"pid={os.getpid()}\n")
        return self

    def __exit__(self, *_):
        self.path.unlink(missing_ok=True)


def atomic_save(payload, path):
    """Replace a checkpoint only after a full file is written and flushed."""
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                                      dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            torch.save(payload, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, path)
        # Directory fsync improves durability on POSIX. Windows does not
        # expose an equivalent here, but os.replace still avoids partial files.
        if os.name != "nt":
            dirfd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
    finally:
        temp_path.unlink(missing_ok=True)


def read_corpus(path, max_mib):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"Corpus must be a regular local file: {path}")
    limit = max_mib * MIB
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"{path} exceeds {max_mib} MiB per-file budget")
    try:
        raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not valid UTF-8") from exc
    return raw


def load_corpora(args, context):
    raw = read_corpus(args.data, args.max_corpus_mib)
    if args.validation is not None:
        if Path(args.data).resolve() == Path(args.validation).resolve():
            raise ValueError("Training and validation paths must be different")
        train_bytes = raw
        val_bytes = read_corpus(args.validation, args.max_corpus_mib)
        if train_bytes == val_bytes:
            raise ValueError("Training and validation corpora have identical content")
    else:
        # Stable contiguous split; unlike a fallback to training data, this
        # never evaluates on the same byte offsets used for training.
        boundary = len(raw) * 9 // 10
        train_bytes, val_bytes = raw[:boundary], raw[boundary:]
    if min(len(train_bytes), len(val_bytes)) <= context:
        raise ValueError(f"Each split must exceed {context} bytes; train={len(train_bytes)}, "
                         f"validation={len(val_bytes)}. Supply a larger corpus or separate --validation.")
    # Byte-level tokenizer means these compact uint8 CPU tensors hold the
    # complete corpus. Convert only sampled minibatches to int64.
    train = torch.frombuffer(bytearray(train_bytes), dtype=torch.uint8)
    val = torch.frombuffer(bytearray(val_bytes), dtype=torch.uint8)
    identity = {
        "train_sha256": hashlib.sha256(train_bytes).hexdigest(),
        "val_sha256": hashlib.sha256(val_bytes).hexdigest(),
        "train_bytes": len(train_bytes),
        "val_bytes": len(val_bytes),
    }
    return train, val, identity


def batches_at(source, starts, context, device):
    x = torch.stack([source[i:i + context] for i in starts]).to(device=device, dtype=torch.long)
    y = torch.stack([source[i + 1:i + context + 1] for i in starts]).to(device=device, dtype=torch.long)
    return x, y


def validation_starts(n_bytes, context, window_count):
    """Fixed, deterministic evaluation positions spread over held-out bytes."""
    largest_start = n_bytes - context - 1
    n = min(window_count, largest_start + 1)
    if n == 1:
        return [0]
    return [i * largest_start // (n - 1) for i in range(n)]


@torch.no_grad()
def evaluate(model, source, starts, profile, guard):
    model.eval()
    total = 0.0
    for i in range(0, len(starts), profile.batch_size):
        guard.check()
        offsets = starts[i:i + profile.batch_size]
        x, y = batches_at(source, offsets, profile.context, profile.device)
        _, loss, _ = model(x, y)
        value = float(loss.item())
        if not math.isfinite(value):
            raise RuntimeError("Non-finite validation loss; last saved checkpoint retained")
        total += value * len(offsets)
    return total / len(starts)


def configure_device(args, profile, guard):
    guard.check(force_poll=True)
    if profile.device == "cpu":
        torch.set_num_threads(args.cpu_threads)
        return
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA not available. Install a CUDA-enabled PyTorch build or use --profile cpu-smoke")
    torch.cuda.set_device(0)
    total = torch.cuda.get_device_properties(0).total_memory
    cap = min(int(args.vram_gib * GIB), int(total * 0.5))
    free, _ = torch.cuda.mem_get_info(0)
    if free < cap + GIB:
        raise RuntimeError("GPU has insufficient free memory for the configured cap plus 1 GiB headroom")
    torch.cuda.set_per_process_memory_fraction(cap / total, 0)
    # FP32 training avoids device-specific mixed precision compatibility
    # and scaling issues. This small profile fits comfortably in its cap.
    print(f"GPU {torch.cuda.get_device_name(0)}: allocator cap {cap / GIB:.2f} GiB "
          f"of {total / GIB:.2f} GiB; not a guarantee of total GPU usage.", flush=True)
    print(f"Temperature stop threshold {args.max_temp:g} C. All visible NVIDIA temperatures are polled.", flush=True)


def model_payload(model, step, best_loss, identity):
    return {
        "config": asdict(model.config),
        "model_state": model.state_dict(),
        "tokenizer": "utf8-bytes-256",
        "extra": {"training_step": step, "best_val_loss": best_loss, **identity},
    }


def save_latest(path, model, optimizer, generator, step, best_loss, best_step, bad_evals,
                last_eval_step, best_state, identity, settings, device):
    payload = model_payload(model, step, best_loss, identity)
    payload.update({
        "format": FORMAT,
        "optimizer_state": optimizer.state_dict(),
        "train_rng": generator.get_state(),
        "cpu_rng": torch.get_rng_state(),
        "cuda_rng": torch.cuda.get_rng_state(0) if device == "cuda" else None,
        "step": step,
        "best_loss": best_loss,
        "best_step": best_step,
        "bad_evals": bad_evals,
        "last_eval_step": last_eval_step,
        "best_model_state": best_state,
        "identity": identity,
        "settings": settings,
    })
    atomic_save(payload, path)


def log_metric(path, record):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, allow_nan=False) + "\n")


def settings_for(args, profile):
    return {
        "profile": args.profile,
        "architecture": asdict(profile),
        "seed": args.seed,
        "lr": args.lr,
        "eval_windows": args.eval_windows,
        "eval_every": args.eval_every,
        "patience": args.patience,
        "min_delta": args.min_delta,
    }


def train_loop(args, run_dir, guard):
    profile = PROFILES[args.profile]
    cfg = SpedicusConfig(block_size=profile.context, n_layer=profile.layers,
                      n_head=profile.heads, n_embd=profile.dim, dropout=0.0)
    train, val, identity = load_corpora(args, profile.context)
    starts = validation_starts(len(val), profile.context, args.eval_windows)
    settings = settings_for(args, profile)
    latest = run_dir / "latest.pt"
    best = run_dir / "best.pt"
    metrics = run_dir / "metrics.jsonl"
    if not args.resume and (latest.exists() or best.exists() or metrics.exists()):
        raise ValueError("Run directory already contains results. Use --resume or choose a new directory.")
    if args.resume and not latest.exists():
        raise ValueError("--resume requires an existing latest.pt checkpoint")

    configure_device(args, profile, guard)
    torch.manual_seed(args.seed)
    if profile.device == "cuda":
        torch.cuda.manual_seed(args.seed)
    generator = torch.Generator(device="cpu")
    generator.manual_seed(args.seed + 1)
    model = SpedicusLM(cfg).to(profile.device)
    # foreach=False reduces optimizer peak allocator use.
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.1, foreach=False)
    step, best_loss, best_step, bad_evals, last_eval_step = 0, math.inf, -1, 0, -1
    best_state = None
    if args.resume:
        ckpt = torch.load(latest, weights_only=True, map_location="cpu")
        if ckpt.get("format") != FORMAT or ckpt.get("tokenizer") != "utf8-bytes-256":
            raise ValueError("Unsupported unattended-run checkpoint format")
        if ckpt.get("identity") != identity or ckpt.get("settings") != settings or ckpt.get("config") != asdict(cfg):
            raise ValueError("Corpus or training settings changed. Use the original data/settings or a new run directory.")
        model.load_state_dict(ckpt["model_state"])
        optimizer.load_state_dict(ckpt["optimizer_state"])
        generator.set_state(ckpt["train_rng"])
        torch.set_rng_state(ckpt["cpu_rng"])
        if profile.device == "cuda":
            torch.cuda.set_rng_state(ckpt["cuda_rng"], 0)
        step = int(ckpt["step"])
        best_loss = float(ckpt["best_loss"])
        best_step = int(ckpt["best_step"])
        bad_evals = int(ckpt["bad_evals"])
        last_eval_step = int(ckpt["last_eval_step"])
        best_state = ckpt.get("best_model_state")
        if best_step >= 0:
            if best_state is None:
                raise ValueError("Stored best model is missing from the resume checkpoint")
            # latest.pt is the authoritative transaction. Restore best.pt
            # from its stored CPU snapshot even if the previous process was
            # interrupted between the two atomic file writes.
            payload = model_payload(model, best_step, best_loss, identity)
            payload["model_state"] = best_state
            atomic_save(payload, best)
        del ckpt
        print(f"Resumed run at optimizer step {step}", flush=True)

    print(f"Profile={args.profile}; parameters={sum(p.numel() for p in model.parameters()):,}; "
          f"train bytes={len(train):,}; held-out bytes={len(val):,}; fixed eval windows={len(starts)}", flush=True)
    print(f"Stop file: {guard.stop_file}; max cumulative steps={args.max_steps}, "
          f"session budget={args.max_hours:g} h", flush=True)

    def checkpoint():
        save_latest(latest, model, optimizer, generator, step, best_loss, best_step, bad_evals,
                    last_eval_step, best_state, identity, settings, profile.device)

    def do_eval(train_loss=None):
        nonlocal best_loss, best_step, bad_evals, last_eval_step, best_state
        loss = evaluate(model, val, starts, profile, guard)
        improved = loss < best_loss - args.min_delta
        if improved:
            best_loss, best_step, bad_evals = loss, step, 0
            # A CPU clone is independent of the model's later updates.
            best_state = {key: tensor.detach().cpu().clone() for key, tensor in model.state_dict().items()}
        else:
            bad_evals += 1
        last_eval_step = step
        checkpoint()
        if improved:
            payload = model_payload(model, best_step, best_loss, identity)
            payload["model_state"] = best_state
            atomic_save(payload, best)
        log_metric(metrics, {"step": step, "train_loss": train_loss, "val_loss": loss,
                             "best_val_loss": best_loss, "improved": improved})
        print(f"Step {step}: train={train_loss if train_loss is not None else 'n/a'}, "
              f"heldout={loss:.4f}, best={best_loss:.4f}, stale={bad_evals}/{args.patience}", flush=True)

    # Do not save a potentially partially modified model after an optimizer
    # OOM or other unexpected exception. Last fully written checkpoint remains.
    last_train_loss = None
    reason = None
    failed = False
    pending_batch_rng = None
    try:
        if step >= args.max_steps:
            reason = "Cumulative optimizer-step budget already reached"
        elif bad_evals >= args.patience:
            reason = "Early stopping already reached; use a new run to change configuration"
        else:
            if last_eval_step < 0:
                do_eval()
            while step < args.max_steps:
                guard.check()
                model.train()
                optimizer.zero_grad(set_to_none=True)
                pending_batch_rng = generator.get_state()
                total = 0.0
                for _ in range(profile.accumulation):
                    guard.check()
                    indices = torch.randint(0, len(train) - profile.context, (profile.batch_size,),
                                            generator=generator).tolist()
                    x, y = batches_at(train, indices, profile.context, profile.device)
                    _, loss, _ = model(x, y)
                    scalar = float(loss.item())
                    if not math.isfinite(scalar):
                        raise RuntimeError("Non-finite training loss; last checkpoint retained")
                    (loss / profile.accumulation).backward()
                    total += scalar
                guard.check()
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0, error_if_nonfinite=True)
                optimizer.step()
                step += 1
                pending_batch_rng = None
                last_train_loss = round(total / profile.accumulation, 6)
                if step == args.max_steps or step % args.eval_every == 0:
                    do_eval(last_train_loss)
                    if bad_evals >= args.patience:
                        reason = "Early stopping: held-out loss stopped improving"
                        break
                elif step % args.save_every == 0:
                    checkpoint()
                    print(f"Step {step}: checkpoint saved (train={last_train_loss})", flush=True)
                if args.step_rest > 0:
                    time.sleep(args.step_rest)
            if reason is None:
                reason = "Cumulative optimizer-step budget reached"
    except GracefulStop as stop:
        reason = str(stop)
        failed = stop.failed
        if pending_batch_rng is not None:
            generator.set_state(pending_batch_rng)
    # Signal handlers only set a flag. If a stop occurred partway through
    # gradient accumulation, the unfinished gradients are deliberately discarded.
    optimizer.zero_grad(set_to_none=True)
    checkpoint()
    print(f"Stopped: {reason}. Latest checkpoint: {latest}", flush=True)
    if best.exists():
        print(f"Best held-out checkpoint: {best}", flush=True)
    else:
        print("No completed evaluation yet; no best checkpoint exists.", flush=True)
    return 1 if failed else 0


def positive_int(value):
    result = int(value)
    if result <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return result


def finite_range(lo, hi):
    def convert(value):
        result = float(value)
        if not math.isfinite(result) or not lo <= result <= hi:
            raise argparse.ArgumentTypeError(f"must be between {lo} and {hi}")
        return result
    return convert


def make_parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", required=True, help="Approved local UTF-8 training text")
    p.add_argument("--validation", help="Separate approved held-out UTF-8 text (default: final 10%% of training file)")
    p.add_argument("--run-dir", default="runs/arbor-local", help="Output directory; checkpoints and STOP live here")
    p.add_argument("--profile", choices=PROFILES, default="gpu8")
    p.add_argument("--resume", action="store_true", help="Resume matching latest.pt instead of initializing")
    p.add_argument("--max-steps", type=positive_int, default=3000, help="Absolute cumulative optimizer-step cap")
    p.add_argument("--max-hours", type=finite_range(0.0001, 24), default=4.0, help="Wall-clock cap per invocation, hours")
    p.add_argument("--eval-every", type=positive_int, default=100)
    p.add_argument("--eval-windows", type=positive_int, default=16)
    p.add_argument("--save-every", type=positive_int, default=50)
    p.add_argument("--patience", type=positive_int, default=5)
    p.add_argument("--min-delta", type=finite_range(0, 1), default=0.001)
    p.add_argument("--lr", type=finite_range(0.000001, 0.01), default=0.0003)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--vram-gib", type=finite_range(0.5, 4), default=4.0, help="PyTorch CUDA allocator cap, also limited to 50%% of GPU")
    p.add_argument("--max-temp", type=finite_range(50, 80), default=75.0, help="Temperature stop threshold in C")
    p.add_argument("--cpu-threads", type=positive_int, default=2)
    p.add_argument("--max-corpus-mib", type=positive_int, default=32, help="Per-file input budget in MiB (max 128)")
    p.add_argument("--step-rest", type=finite_range(0, 5), default=0.05, help="Seconds of pause between optimizer steps")
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    if not 0 <= args.seed < 2**32 - 1 or args.max_corpus_mib > 128 or args.eval_windows > 128 or args.cpu_threads > 8:
        raise ValueError("Seed must be 0 <= seed < 2**32-1, corpus cap <=128 MiB, eval windows <=128, CPU threads <=8")
    run_dir = Path(args.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    guard = Guard(args, PROFILES[args.profile].device, run_dir)
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, guard.on_signal)
    try:
        with RunLock(run_dir):
            guard.check(force_poll=True)
            return train_loop(args, run_dir, guard)
    except GracefulStop as stop:
        print(f"Stopped before training: {stop}", flush=True)
        return 1 if stop.failed else 0
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"Training halted: {exc}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
