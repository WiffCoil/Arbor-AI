"""Make a picture larger and sharper, and find things in photos. Both on this computer.

Enlarging does what Upscayl does, with Real-ESRGAN, the engine that Upscayl is built on (BSD
3-Clause license). Finding things does what Ultralytics YOLO is known for, with the YOLOX model
(Apache License 2.0). The programs of Upscayl and Ultralytics themselves may only be built into
projects under their own license, so nothing of them is in here.
"""
import json
import re
import shutil
import tempfile
from pathlib import Path

from . import addons

KINDS = (".jpg", ".jpeg", ".png", ".webp")
PROGRAM = "realesrgan-ncnn-vulkan.exe" if addons.WINDOWS else "realesrgan-ncnn-vulkan"
MODELS = {"photo": "realesrgan-x4plus", "drawing": "realesrgan-x4plus-anime"}
MOST = {2: 4096, 4: 2560}  # The longest side that may come in.
SURE = 0.45  # Below this it sees things that are not there.
AT_ONCE = 20  # Pictures searched by one program, so that Stop works and it says how far it is.
NAMES = ("person,bicycle,car,motorcycle,airplane,bus,train,truck,boat,traffic light,fire hydrant,stop sign,parking meter,bench,bird,cat,"
         "dog,horse,sheep,cow,elephant,bear,zebra,giraffe,backpack,umbrella,handbag,tie,suitcase,frisbee,skis,snowboard,sports ball,kite,"
         "baseball bat,baseball glove,skateboard,surfboard,tennis racket,bottle,wine glass,cup,fork,knife,spoon,bowl,banana,apple,sandwich,"
         "orange,broccoli,carrot,hot dog,pizza,donut,cake,chair,couch,potted plant,bed,dining table,toilet,tv,laptop,mouse,remote,keyboard,"
         "cell phone,microwave,oven,toaster,sink,refrigerator,book,clock,vase,scissors,teddy bear,hair drier,toothbrush").split(",")
ALSO = {"people": "person", "man": "person", "woman": "person", "child": "person", "human": "person", "face": "person", "bike": "bicycle",
        "motorbike": "motorcycle", "plane": "airplane", "ship": "boat", "sofa": "couch", "plant": "potted plant", "table": "dining table",
        "television": "tv", "phone": "cell phone", "fridge": "refrigerator", "ball": "sports ball", "glass": "wine glass", "mug": "cup",
        "puppy": "dog", "kitten": "cat", "computer": "laptop", "doughnut": "donut", "teddy": "teddy bear"}
GROUPS = {"animal": NAMES[14:24], "pet": ["cat", "dog"], "vehicle": NAMES[1:9], "food": NAMES[46:56]}


class PictureError(Exception):
    pass


def _work(box, addon, job):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        file = Path(temp) / "job.json"
        file.write_text(json.dumps(job), encoding="utf-8")
        return json.loads(addons.work(addon, "picture", file, stopping=box.stopping).strip().splitlines()[-1])


def enlarge(box, source, times, kind):
    """Returns (the finished file in a temporary folder, that folder, its width, its height)."""
    if source.suffix.lower() not in KINDS:
        raise PictureError("This can enlarge jpg, png and webp pictures.")
    if times not in MOST or kind not in MODELS:
        raise PictureError("times is 2 or 4, and kind is photo or drawing.")
    tools = addons.get(box.home, "scenes", box.stopping, box.online, box.tell)
    program = addons.get(box.home, "enlarge", box.stopping, box.online, box.tell)
    base = program.parent
    work = Path(tempfile.mkdtemp(prefix="new-", dir=base))
    try:
        size = _work(box, tools, {"do": "open", "file": str(source), "to": str(work / "before.png"), "most": MOST[times]})
        if size["large"]:
            raise PictureError(f"It is {size['wide']} by {size['high']} already. For {times} times larger, the longest side may be {MOST[times]} pixels.")
        box.tell("Making the picture larger. Without a graphics card this can take several minutes.")
        box.rest()  # The chat model makes room on the card. It loads again by itself.
        room = box.card_room()
        tile = "0" if room is None or room >= 4 else "128"  # Small pieces need little of the card. 0 is as the program likes.
        try:
            # Always four times: that is what these models learned. Seen from the addons folder, because
            # the program cannot open every name that Windows allows.
            said = addons.run([program / PROGRAM, "-i", f"{work.name}/before.png", "-o", f"{work.name}/after.png", "-n", MODELS[kind],
                               "-s", "4", "-t", tile, "-m", f"{program.name}/models"], box.stopping, 3600, base, both=True, watched=False)
        except addons.AddonError as exc:
            if box.stopping.is_set():
                raise
            raise PictureError("The program for enlarging could not use a graphics card on this PC. A newer driver for the card may help. "
                               f"It said: {str(exc)[-200:]}") from exc
        if not (work / "after.png").is_file():
            raise PictureError(f"The program made no picture. It said: {said.strip()[-300:]}")
        done = work / f"done{'.jpg' if source.suffix.lower() in ('.jpg', '.jpeg') else '.png'}"
        wide, high = size["wide"] * times, size["high"] * times
        if _work(box, tools, {"do": "close", "file": str(work / "after.png"), "before": str(work / "before.png"), "to": str(done),
                              "wide": wide, "high": high})["wrong"]:
            raise PictureError("The graphics card made a garbled picture, so it was thrown away. A newer driver for the card may help.")
        return done, work, wide, high
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def meant(what):
    """The things a word such as "dogs" or "animals" stands for. Raises if it knows none of them."""
    wanted = []
    for word in re.split(r",|\band\b|\bor\b", what.lower()):
        word = re.sub(r"^(the|an?|any|all|my)\s+", "", word.strip())
        for guess in (word, re.sub(r"s$", "", word), re.sub(r"es$", "", word), re.sub(r"ies$", "y", word), re.sub(r"ves$", "fe", word)):
            if hit := GROUPS.get(guess) or [n for n in (ALSO.get(guess, guess),) if n in NAMES]:
                wanted += hit
                break
        else:
            if word:
                raise PictureError(f"It has not learned to find: {word}. It knows {', '.join(NAMES)}. For anything else, use look_at on one picture.")
    return wanted


def find(box, target, what, marked=None):
    """What is in a picture, or in all pictures of a folder: ([{"file", "found"}], what was meant)."""
    wanted = meant(what)
    files = sorted(p for p in target.iterdir() if p.suffix.lower() in KINDS) if target.is_dir() else [target]
    if not files or not files[0].is_file() or files[0].suffix.lower() not in KINDS:
        raise PictureError(f"There is no jpg, png or webp picture at {target}")
    addon, results = addons.get(box.home, "finder", box.stopping, box.online, box.tell), []
    for start in range(0, len(files), AT_ONCE):
        if start:
            box.tell(f"Looked at {start} of {len(files)} pictures.")
        results += _work(box, addon, {"do": "find", "files": [str(f) for f in files[start:start + AT_ONCE]], "model": str(addon / "yolox_s.onnx"),
                                      "names": NAMES, "sure": SURE, "only": wanted, "to": str(marked) if marked else ""})
    return results, wanted
