"""Work on pictures with an addon: python picture_worker.py ADDON_FOLDER JOB_FILE

The job is JSON with "do":
  "open":  {"file", "to", "most"}: make an upright PNG of a picture, for the enlarging program
  "close": {"file", "to", "wide", "high"}: bring what the program made to the size that was asked for
  "find":  {"files", "model", "names", "sure", "to"}: what is in each picture, and with "to" a copy with frames
Prints JSON.
"""
import json
import sys
from pathlib import Path


def opened(file):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 200_000_000  # More than any camera makes. A harmful file can claim to be endless.
    picture = ImageOps.exif_transpose(Image.open(file))  # Phones store turned photos lying down.
    return picture.convert("RGBA" if picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info else "RGB")


def gray(picture):
    """Its rough shades, to compare two pictures."""
    return list(picture.convert("RGB").convert("L").resize((16, 16)).tobytes())


def opening(job):
    picture = opened(job["file"])
    if max(picture.size) > job["most"]:
        return {"wide": picture.width, "high": picture.height, "large": True}
    picture.save(job["to"])
    return {"wide": picture.width, "high": picture.height, "large": False}


def closing(job):
    from PIL import Image
    made, before = opened(job["file"]), opened(job["before"])
    # With some drivers the program makes a black or garbled picture and says that all went well.
    off = [abs(a - b) for a, b in zip(gray(made), gray(before))]
    if sum(off) / len(off) > 25:
        return {"wrong": True}
    if made.size != (job["wide"], job["high"]):
        made = made.resize((job["wide"], job["high"]), Image.LANCZOS)
    if job["to"].lower().endswith((".jpg", ".jpeg")):
        made.convert("RGB").save(job["to"], quality=95, subsampling=0)
    else:
        made.save(job["to"])
    return {"wrong": False}


def frames(output, scale, sure):
    """From the numbers of a YOLOX model to [(which thing, how sure, left, top, right, bottom)]."""
    import numpy as np
    places, steps = [], []
    for step in (8, 16, 32):
        side = 640 // step
        down, across = np.mgrid[:side, :side]
        places.append(np.stack((across, down), 2).reshape(-1, 2))
        steps.append(np.full((side * side, 1), step))
    places, steps = np.concatenate(places), np.concatenate(steps)
    middle, size = (output[:, :2] + places) * steps, np.exp(output[:, 2:4]) * steps
    chances = output[:, 4:5] * output[:, 5:]
    kind, chance = chances.argmax(1), chances.max(1)
    corners = np.concatenate((middle - size / 2, middle + size / 2), 1) / scale
    found = []
    for n in sorted(np.flatnonzero(chance >= sure), key=lambda n: -chance[n]):
        a = corners[n]
        for other, _, *b in found:  # The same thing is found many times. The surest one stays.
            if other == kind[n]:
                both = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
                if both > 0.45 * ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both):
                    break
        else:
            found.append((int(kind[n]), float(chance[n]), *map(float, a)))
    return found


def finding(job):
    import numpy as np
    import onnxruntime
    from PIL import Image, ImageDraw, ImageFont
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3
    model, results = onnxruntime.InferenceSession(job["model"], options, providers=["CPUExecutionProvider"]), []
    for file in job["files"]:
        try:
            picture = opened(file).convert("RGB")
        except Exception as exc:  # One broken file does not end the job.
            results.append({"file": file, "problem": str(exc)[:200]})
            continue
        scale = 640 / max(picture.size)
        small = picture.resize([max(1, round(n * scale)) for n in picture.size], Image.BILINEAR)
        sheet = Image.new("RGB", (640, 640), (114, 114, 114))
        sheet.paste(small)
        numbers = np.asarray(sheet, np.float32)[:, :, ::-1].transpose(2, 0, 1)[None]
        found = frames(model.run(None, {model.get_inputs()[0].name: numbers})[0][0], scale, job["sure"])
        results.append({"file": file, "found": [[job["names"][kind], round(chance, 2)] for kind, chance, *_ in found]})
        if job.get("to"):
            wanted, line = job.get("only"), max(2, max(picture.size) // 300)
            draw, font = ImageDraw.Draw(picture), ImageFont.load_default(max(12, max(picture.size) // 45))
            for kind, _, *corners in reversed(found):
                if wanted and job["names"][kind] not in wanted:
                    continue
                color = ["#ff4d4d", "#ffb020", "#33cc66", "#33bbff", "#b388ff", "#ff66c4"][kind % 6]
                draw.rectangle([min(max(0, c), picture.size[n % 2] - 1) for n, c in enumerate(corners)], outline=color, width=line)
                label = draw.textbbox((max(0, corners[0]) + line * 2, max(0, corners[1]) + line * 2), job["names"][kind], font)
                draw.rectangle((label[0] - line, label[1] - line, label[2] + line, label[3] + line), fill=color)
                draw.text((max(0, corners[0]) + line * 2, max(0, corners[1]) + line * 2), job["names"][kind], "black", font)
            picture.save(job["to"], quality=92)
    return results


if __name__ == "__main__":
    sys.path.insert(0, sys.argv[1])
    job = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    print(json.dumps({"open": opening, "close": closing, "find": finding}[job["do"]](job)))
