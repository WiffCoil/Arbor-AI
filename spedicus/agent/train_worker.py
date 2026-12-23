"""Train an add-on for the model: python train_worker.py ADDON_FOLDER train|convert JOB_FILE

The job is JSON; see training.py, which starts this in a program of its own.
train    learns from the examples and writes addon.pt, with only what was learned. Carries on where it stopped.
convert  puts what was learned into a copy of the model and writes it as model.gguf (and eyes.gguf).
Everything is read from this computer's disk; the internet is switched off.
"""
import json
import math
import os
import random
import sys
import threading
import time
from pathlib import Path

PLACES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj",
          "in_proj_qkv", "in_proj_z", "out_proj"]  # Both kinds of attention of Qwen 3.5, and what follows them.
SAVE_EVERY = 180  # Seconds.
PIECE = 128  # Words are scored this many at a time: the model knows 248,000, so each one takes much memory.


def pieces(messages, tools, template):
    """The conversation as the model sees it: [(text, learn it?)]. It learns what the assistant
    wrote after the last thing the user said. All before that is only there to be read."""
    text, start, end = template(messages, tools), "<|im_start|>", "<|im_end|>"
    turns = text.split(start)[1:]
    last = max(i for i, turn in enumerate(turns) if turn.startswith("user\n") and "<tool_response>" not in turn[:30])
    found = []
    for i, turn in enumerate(turns):
        head = "assistant\n"
        if i > last and turn.startswith(head):
            empty = "<think>\n\n</think>\n\n"  # What the model is given when it answers without thinking.
            head += empty if turn[len(head):].startswith(empty) else ""
            answer, _, rest = turn[len(head):].partition(end)
            found += [(start + head, False), (answer + end, True), (rest, False)]
        else:
            found.append((start + turn, False))
    return [(piece, learn) for piece, learn in found if piece]


def load(job, torch):
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    card = torch.cuda.is_available()
    if card:  # Without this, Windows quietly moves the rest to normal memory, which is many times slower.
        free, total = torch.cuda.mem_get_info()
        torch.cuda.set_per_process_memory_fraction(min(1.0, free / total))
    elif not job.get("no_card"):
        sys.exit("The training tools cannot use the graphics card. Update the NVIDIA driver, restart the PC and try again.")
    small = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                               bnb_4bit_compute_dtype=torch.bfloat16,
                               llm_int8_skip_modules=["lm_head", "in_proj_a", "in_proj_b"])  # Tiny and sensitive.
    model = AutoModelForCausalLM.from_pretrained(job["base"], dtype=torch.bfloat16, quantization_config=small,
                                                 device_map={"": 0 if card else "cpu"}, local_files_only=True)
    model.config.use_cache = False
    model.gradient_checkpointing_enable({"use_reentrant": False})
    torch.manual_seed(0)
    rank = job.get("rank", 16)  # As much for alpha, so what was learned counts once, as it is.
    return get_peft_model(model, LoraConfig(r=rank, lora_alpha=rank, lora_dropout=0.05, target_modules=PLACES,
                                            task_type="CAUSAL_LM"))


def train(job, folder):
    import torch
    import torch.utils.checkpoint
    from peft import get_peft_model_state_dict, set_peft_model_state_dict
    from transformers import AutoTokenizer
    words = AutoTokenizer.from_pretrained(job["base"], local_files_only=True)

    def template(messages, tools):
        return words.apply_chat_template(messages, tools=tools, tokenize=False)

    def read(name):
        found = []
        for line in (folder / name).read_text(encoding="utf-8").splitlines():
            example, ids, learn = json.loads(line), [], []
            for piece, wanted in pieces(example["messages"], example.get("tools"), template):
                new = words(piece, add_special_tokens=False)["input_ids"]
                ids, learn = ids + new, learn + [wanted] * len(new)
            found.append((ids, learn))
        return found
    lessons, held = read("examples.jsonl"), read("held.jsonl")
    model = load(job, torch)
    inner, where = model.get_base_model(), next(model.parameters()).device
    longest = [job.get("longest", 4096)]
    skipped = set()

    def loss_of(example, learning):
        """How surprised the model is by the answer, or None if the example is too long for this card."""
        ids, learn = example
        if len(ids) > longest[0]:
            skipped.add(id(example))
            return None
        try:
            ids = torch.tensor([ids], device=where)
            spots = torch.tensor([i - 1 for i, wanted in enumerate(learn) if wanted and i], device=where)
            state, total = inner.model(input_ids=ids).last_hidden_state[0], 0.0

            def score(some):
                return torch.nn.functional.cross_entropy(inner.lm_head(state[some]).float(), ids[0, some + 1],
                                                         reduction="sum") / len(spots)
            for some in spots.split(PIECE):
                total = total + (torch.utils.checkpoint.checkpoint(score, some, use_reentrant=False) if learning
                                 else score(some))
            if learning:
                (total / job["group"]).backward()
            return float(total)
        except torch.OutOfMemoryError:
            pass  # Freed below, once the error no longer holds on to the memory.
        torch.cuda.empty_cache()
        longest[0] = len(example[0]) - 1
        skipped.add(id(example))
        if longest[0] < 512:
            sys.exit("The graphics card does not have enough free memory. Close games and other programs that use it.")
        return None

    def exam():
        model.eval()
        with torch.no_grad():
            found = [loss_of(e, False) for e in held]
        model.train()
        return found

    def averages():
        """One number for each time it was tested, over the held-out examples that always fitted."""
        fair = [i for i in range(len(held)) if all(score[i] is not None for score in scores)]
        return [round(sum(score[i] for i in fair) / max(1, len(fair)), 4) for score in scores]

    learned = [p for p in model.parameters() if p.requires_grad]
    helper = torch.optim.AdamW(learned, lr=job["rate"], weight_decay=0.01)
    round_steps = math.ceil(len(lessons) / job["group"])
    steps, kept = round_steps * job["rounds"], folder / "state.pt"
    if kept.exists():
        state = torch.load(kept, map_location="cpu", weights_only=True)
        set_peft_model_state_dict(model, state["learned"])
        helper.load_state_dict(state["helper"])
        step, scores, losses, best = state["step"], state["scores"], state["losses"], state["best"]
        longest[0] = min(longest[0], state["longest"])
    else:
        step, losses, best, scores = 0, [], None, [exam()]

    def write(name, content):
        torch.save(content, folder / (name + ".tmp"))
        (folder / (name + ".tmp")).replace(folder / name)

    def save():
        write("state.pt", {"learned": get_peft_model_state_dict(model), "helper": helper.state_dict(), "step": step,
                           "scores": scores, "losses": losses, "best": best, "longest": longest[0]})

    def tell(**more):
        draft = folder / "progress.tmp"
        draft.write_text(json.dumps({"step": step, "steps": steps, "losses": losses, "scores": averages(),
                                     "skipped": len(skipped), **more}), encoding="utf-8")
        for _ in range(20):
            try:
                return draft.replace(folder / "progress.json")
            except PermissionError:  # On Windows, while the page is reading it.
                time.sleep(0.05)
    tell()
    saved, done = time.monotonic(), averages()[-1] > min(averages())
    model.train()
    while step < steps and not done:
        order = list(range(len(lessons)))
        random.Random(step // round_steps).shuffle(order)
        at = step % round_steps * job["group"]
        rate = job["rate"] * min(1, (step + 1) / max(1, steps * 0.05)) * max(0.05, 1 - step / steps)
        for group in helper.param_groups:
            group["lr"] = rate
        torch.manual_seed(step)
        found = [x for x in (loss_of(lessons[i], True) for i in order[at:at + job["group"]]) if x is not None]
        if any(not math.isfinite(x) for x in found):
            sys.exit("The training went wrong: the numbers became too large. Nothing was changed.")
        torch.nn.utils.clip_grad_norm_(learned, 1.0)
        if found:
            helper.step()
            losses.append(round(sum(found) / len(found), 4))
        helper.zero_grad(set_to_none=True)
        step += 1
        if step % round_steps == 0:
            scores.append(exam())
            if averages()[-1] <= min(averages()):
                best = step
                write("addon.pt", get_peft_model_state_dict(model))
            else:
                done = True  # It has begun to learn the examples by heart.
            save()
        elif time.monotonic() - saved > job.get("save_every", SAVE_EVERY):
            save()
            saved = time.monotonic()
        tell()
        if step == job.get("stop_at"):
            os._exit(3)  # For the tests: as if the power went off.
    if len(skipped) > len(lessons) // 2:
        sys.exit("Most examples are too long for the memory of this graphics card.")
    tell(finished=True, better=best is not None)


def convert(job, folder):
    """The add-on is added while the model is being copied, so there is no second full copy on the disk."""
    import torch
    sys.path.insert(0, str(Path(job["converter"]) / "gguf-py"))
    sys.path.insert(0, job["converter"])
    import convert_hf_to_gguf as program
    from conversion import LazyTorchTensor, ModelBase
    learned = torch.load(folder / "addon.pt", map_location="cpu", weights_only=True)
    parts, used = {}, set()
    for name, value in learned.items():
        place, _, kind = name.removeprefix("base_model.model.model.").rpartition(".lora_")
        parts.setdefault(f"model.{place}.weight", {})[kind[0]] = LazyTorchTensor.from_eager(value.float())
    plain = ModelBase.index_tensors

    def index(self, *args, **more):
        found = plain(self, *args, **more)
        for name, part in parts.items():
            if name in found:
                used.add(name)
                found[name] = lambda old=found[name], part=part: (
                    lambda tensor: (tensor.float() + part["B"] @ part["A"]).to(tensor.dtype))(old())
        return found
    ModelBase.index_tensors = index
    for out, more in (("model.gguf", ["--no-mtp"]), ("eyes.gguf", ["--mmproj"])):
        if out == "eyes.gguf" and not job["eyes"]:
            continue
        sys.argv = ["convert", job["base"], "--outfile", str(folder / out), "--outtype",
                    "bf16" if out == "model.gguf" else "f16", *more]
        program.main()
        if out == "model.gguf" and used != set(parts):
            sys.exit("What was learned does not fit this model. Nothing was changed.")


def main(addon, what, job):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      TOKENIZERS_PARALLELISM="false")
    sys.path.insert(0, addon)

    def leash():  # Spedicus holds the other end. When it is gone, so is this program.
        os.read(0, 1)
        os._exit(1)
    threading.Thread(target=leash, daemon=True).start()
    job = Path(job)
    {"train": train, "convert": convert}[what](json.loads(job.read_text(encoding="utf-8")), job.parent)


if __name__ == "__main__":
    main(*sys.argv[1:4])
