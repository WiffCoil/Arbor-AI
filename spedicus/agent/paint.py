"""Make a picture from a description, on this computer.

The program is stable-diffusion.cpp, which runs Stable Diffusion and the models
that came after it. The model is FLUX.2 klein 4B, by the people who made Stable
Diffusion. Its license (Apache 2.0) also allows pictures that earn money.
"""
import re
import secrets
import shutil
import tempfile
from pathlib import Path

from . import addons

SIZES = {"square": (1024, 1024), "tall": (768, 1344), "wide": (1344, 768)}
SLOW = {"square": (512, 512), "tall": (384, 672), "wide": (672, 384)}  # Without a graphics card.
STEPS = "4"  # What this model was made for. More does not make it better.
PROGRAM = "sd-cli.exe" if addons.WINDOWS else "sd-cli"
# The one thing it will not draw, whoever asks: it is a crime to make or have nearly everywhere.
CHILD = re.compile(r"\b(child(ren)?|kids?|minors?|under-?age|toddlers?|bab(y|ies)|infants?|pre-?teens?|teen(s|ager|agers|age)?"
                   r"|school ?(girl|boy)s?|little (girl|boy)s?|lolis?|shotas?|(\d|1[0-7])[- ]years?[- ]old)\b", re.I)
SEXUAL = re.compile(r"\b(nudes?|nudity|naked|topless|sex(ual|ually|y)?|porn\w*|erotic\w*|nsfw|hentai|genitals?"
                    r"|lingerie|seductive\w*|orgasm\w*|undress\w*)\b", re.I)


class PaintError(Exception):
    pass


def devices(program, stopping):
    """The graphics cards that the program can use. llvmpipe only pretends to be one."""
    listed = addons.run([program / PROGRAM, "--list-devices"], stopping, 60, program)
    return [line.split("\t")[1].strip() for line in listed.splitlines()
            if "\t" in line and not line.startswith("CPU") and "llvmpipe" not in line]


def paint(box, description, shape, like=None):
    """like: a picture, as bytes, that shows how somebody or something in it looks.
    Returns (path of a finished picture in a temporary folder, that folder, what the user should know)."""
    description = " ".join(description.split())
    if not description:
        raise PaintError("Say what should be in the picture.")
    if CHILD.search(description) and SEXUAL.search(description):
        raise PaintError("Spedicus does not make sexual pictures of children.")
    if like and SEXUAL.search(description):  # Nobody can tell from a name or a drawing how old somebody is.
        raise PaintError("Spedicus does not make sexual pictures of a character it looked up.")
    if shape not in SIZES:
        raise PaintError(f"The shape is one of: {', '.join(SIZES)}")
    program = addons.get(box.home, "paint", box.stopping, box.online, box.tell)
    model = addons.get(box.home, "paint-model", box.stopping, box.online, box.tell)
    box.rest()  # The chat model and the picture model rarely fit on one card. It loads again by itself.
    room = box.card_room()
    cards = devices(program, box.stopping) if room != 0 else []
    wide, high = (SIZES if cards else SLOW)[shape]
    # The program keeps to this many GB: what does not fit waits in the memory of the computer.
    limit = ["--backend", "cpu"] if not cards else [] if room is None else ["--max-vram", room]
    box.tell(f"Making the picture on {cards[0]}." if cards else
             "Making the picture on the processor, without the graphics card. This takes 5 to 15 minutes, and the picture is smaller.")
    # Short names, seen from the addons folder: the program cannot open every name that Windows allows.
    base = program.parent
    work = Path(tempfile.mkdtemp(prefix="new-", dir=base))
    try:
        (work / "text.txt").write_text(description, encoding="utf-8")
        if like:
            (work / "like.png").write_bytes(like)  # The program looks at what is inside, not at the ending.
            limit = [*limit, "-r", f"{work.name}/like.png"]
        said = addons.run([
            program / PROGRAM, "--diffusion-model", f"{model.name}/picture.gguf", "--llm", f"{model.name}/words.gguf",
            "--vae", f"{model.name}/colors.safetensors", "--prompt-file", f"{work.name}/text.txt",
            "-o", f"{work.name}/picture.png", "-W", wide, "-H", high, "--steps", STEPS, "--cfg-scale", "1.0",
            "--sampling-method", "euler", "-s", secrets.randbelow(2 ** 31), "--offload-to-cpu", "--attn-type", "flash", *limit,
            "--disable-image-metadata"], box.stopping, 3600, base, both=True, watched=False)
        made = work / "picture.png"
        if not made.is_file() or made.stat().st_size < 1000:
            raise PaintError(f"The program made no picture. It said: {said.strip()[-400:]}")
        return made, work, bool(cards)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
