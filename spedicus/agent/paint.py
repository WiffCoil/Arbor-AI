"""Make a picture from a description, and let it move, on this computer.

The program is stable-diffusion.cpp, which runs Stable Diffusion and the models
that came after it. The model is FLUX.2 klein 4B, by the people who made Stable
Diffusion. Its license (Apache 2.0) also allows pictures that earn money.
FastWan 2.2, with the same license, turns a picture into a few seconds of video.
"""
import re
import secrets
import shutil
import tempfile
from pathlib import Path

from . import addons

SIZES = {"square": (1024, 1024), "tall": (768, 1344), "wide": (1344, 768)}
SLOW = {"square": (512, 512), "tall": (384, 672), "wide": (672, 384)}  # Without a graphics card.
FILM, SLOW_FILM = (480, 832), (384, 672)
PACE, SETTLES = 16, 5  # Pictures in a second of a clip, and how many pass before its colors are steady.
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


def allowed(description):
    description = " ".join(description.split())
    if not description:
        raise PaintError("Say what should be in the picture.")
    if CHILD.search(description) and SEXUAL.search(description):
        raise PaintError("Spedicus does not make sexual pictures of children.")
    return description


def paint(box, description, shape):
    """Returns (path of a finished picture in a temporary folder, that folder, whether a graphics card did it)."""
    description = allowed(description)
    if shape not in SIZES:
        raise PaintError(f"The shape is one of: {', '.join(SIZES)}")
    program = addons.get(box.home, "paint", box.stopping, box.online, box.tell)
    model = addons.get(box.home, "paint-model", box.stopping, box.online, box.tell)
    cards = devices(program, box.stopping)
    wide, high = (SIZES if cards else SLOW)[shape]
    box.tell(f"Making the picture on {cards[0]}." if cards else
             "Making the picture without a graphics card. This takes 5 to 15 minutes, and the picture is smaller.")
    box.rest()  # The chat model and the picture model rarely fit on one card. It loads again by itself.
    return (*_make(box, program, description, "picture.png", [
        "--diffusion-model", f"{model.name}/picture.gguf", "--llm", f"{model.name}/words.gguf",
        "--vae", f"{model.name}/colors.safetensors", "-W", wide, "-H", high, "--steps", STEPS, "--cfg-scale", "1.0",
        "--sampling-method", "euler", "--attn-type", "flash"]), bool(cards))


def move(box, picture, description, seconds):
    """Let a tall picture move as described. Returns (path of the clip, its temporary folder, how many seconds of it
    can be used, whether a card did it). That may be less than was asked. It has no sound."""
    description = allowed(description)
    program = addons.get(box.home, "paint", box.stopping, box.online, box.tell)
    model = addons.get(box.home, "move-model", box.stopping, box.online, box.tell)
    cards = devices(program, box.stopping)
    wide, high = FILM if cards else SLOW_FILM
    # The model counts in fours, and was made for at most 81. Without a card, three seconds have to do.
    frames = 4 * round(min(80 if cards else 48, max(32, seconds * PACE + SETTLES)) / 4) + 1
    box.tell(f"Making it move on {cards[0]}." if cards else "Making it move without a graphics card. This takes 5 to 15 minutes.")
    box.rest()
    return (*_make(box, program, description, "clip.avi", [
        "-M", "vid_gen", "--diffusion-model", f"{model.name}/motion.gguf", "--t5xxl", f"{model.name}/words.gguf",
        "--tae", f"{model.name}/colors.pth", "-W", wide, "-H", high, "--video-frames", frames, "--fps", PACE,
        # The three steps that this model was made for.
        "--steps", "3", "--cfg-scale", "1", "--sampling-method", "lcm", "--sigmas", "1,0.757,0.522,0",
        "--flash-attn", "off,diffusion=on"], picture), (frames - SETTLES) / PACE, bool(cards))


def _make(box, program, description, name, options, picture=None):
    # Short names, seen from the addons folder: the program cannot open every name that Windows allows.
    base = program.parent
    work = Path(tempfile.mkdtemp(prefix="new-", dir=base))
    try:
        (work / "text.txt").write_text(description, encoding="utf-8")
        if picture:
            shutil.copy(picture, work / "first.png")
            options = [*options, "-i", f"{work.name}/first.png"]
        said = addons.run([
            program / PROGRAM, *options, "--prompt-file", f"{work.name}/text.txt", "-o", f"{work.name}/{name}",
            "-s", secrets.randbelow(2 ** 31), "--offload-to-cpu", "--disable-image-metadata"],
            box.stopping, 3600, base, both=True, watched=False)
        made = work / name
        if not made.is_file() or made.stat().st_size < 1000:
            raise PaintError(f"The program made no picture. It said: {said.strip()[-400:]}")
        return made, work
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
