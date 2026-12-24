"""Draw animated scenes: python scene_worker.py ADDON_FOLDER JOB_FILE FFMPEG OUT_FOLDER

The job is JSON: {"wide", "high", "rate", "seed", "scenes": [{"file", "frames", "place", "art":
[{"file", "motion", "from", "stop"}]}]}, with times in seconds. Each scene becomes a video.
"""
import json
import math
import random
import subprocess
import sys
from pathlib import Path

# top color, bottom color, what drifts through it, how it moves (sideways, up) per frame, how many
PLACES = {
    "ocean": ((22, 128, 170), (3, 22, 58), "bubble", (0.4, -5), 26),
    "body": ((120, 14, 30), (44, 4, 14), "cell", (9, 0.6), 22),
    "space": ((8, 8, 30), (34, 16, 66), "star", (-0.5, 0.15), 90),
    "sky": ((62, 142, 226), (176, 220, 246), "cloud", (1.6, 0), 7),
    "nature": ((132, 200, 226), (54, 128, 66), "leaf", (2.2, 2.4), 16),
    "night": ((10, 16, 46), (38, 48, 96), "star", (0.1, 0), 80),
    "fire": ((40, 8, 6), (208, 74, 18), "ember", (0.8, -7), 46),
    "ice": ((96, 160, 206), (222, 240, 250), "snow", (1, 5), 60),
    "desert": ((246, 176, 96), (196, 104, 54), "dust", (5, -0.3), 34),
    "city": ((26, 30, 62), (226, 116, 92), "dust", (1, -1), 18),
    "plain": ((58, 34, 112), (18, 12, 44), "dust", (0.6, -1.2), 30),
}


def ease_in(t):
    """From 0 to 1 with a small overshoot, so that things pop onto the screen."""
    t = min(1, max(0, t)) - 1
    return 1 + 2.4 * t ** 3 + 1.4 * t ** 2


def beat(t):
    """The double thump of a heart, a little over once a second."""
    phase = t * 1.15 % 1
    return math.exp(-((phase - 0.12) / 0.06) ** 2) + 0.6 * math.exp(-((phase - 0.34) / 0.07) ** 2)


def bluer(picture):
    """Red becomes blue and the other way round."""
    from PIL import Image
    r, g, b, *rest = picture.split()
    return Image.merge(picture.mode, (b, g, r, *rest))


class Look:
    """One drawing, moving or not, at any size. Shapes are drawn anew for each picture, so they are always sharp."""

    def __init__(self, file, largest):
        from PIL import Image
        self.film, self.pictures, self.pace, self.kept = None, [], 25, {}
        if file.endswith(".json"):
            from rlottie_python import LottieAnimation
            self.film = LottieAnimation.from_data(Path(file).read_text(encoding="utf-8"))
            self.pace, count = self.film.lottie_animation_get_framerate(), self.film.lottie_animation_get_totalframe()
        elif file.endswith(".svg"):
            import io
            import resvg_py
            made = resvg_py.svg_to_bytes(svg_path=file, width=largest, height=largest)
            self.pictures, count = [Image.open(io.BytesIO(bytes(made))).convert("RGBA")], 1
        else:
            source = Image.open(file)
            count = min(getattr(source, "n_frames", 1), 120)
            for n in range(count):
                source.seek(n)
                self.pictures.append(source.convert("RGBA"))
        # Some drawings are gone for part of their time, such as a drop that has fallen. Leave that part out.
        there = [self.picture(n, 48).getchannel("A").histogram() for n in range(count)] if count > 1 else [[1]]
        there = [sum(level * many for level, many in enumerate(h)) for h in there]
        self.order = [n for n, much in enumerate(there) if much >= 0.35 * max(there)]
        self.kept.clear()

    def picture(self, n, size):
        from PIL import Image
        if self.film:
            made = self.film.lottie_animation_render(frame_num=n, width=size, height=size)
            return Image.frombytes("RGBA", (size, size), bytes(made), "raw", "BGRa")
        if (n, size) not in self.kept:
            if len(self.kept) > 90:
                self.kept.clear()
            self.kept[n, size] = self.pictures[n].resize((size, size), Image.LANCZOS)
        return self.kept[n, size]

    def at(self, t, size):
        return self.picture(self.order[int(t * self.pace) % len(self.order)], size)


class Scene:
    def __init__(self, job, scene, dice):
        self.wide, self.high, self.rate, self.dice = job["wide"], job["high"], job["rate"], dice
        self.frames, self.place = scene["frames"], scene["place"]
        top, bottom, kind, self.drift, count = PLACES[self.place]
        light = dice.uniform(0.82, 1.12)  # Another time of day, so that two scenes in one place differ.
        top, bottom = (tuple(min(255, round(c * light * dice.uniform(0.9, 1.1))) for c in color) for color in (top, bottom))
        self.back = self.backdrop(top, bottom)
        self.bits = [self.bit(kind) for _ in range(count)]
        if scene.get("blue"):
            self.back, self.bits = bluer(self.back), [[bluer(pic), *more] for pic, *more in self.bits]
        self.art, looks = scene["art"][:4], {}
        sizes = {0: [], 1: [800], 2: [520] * 2, 3: [450] * 3, 4: [560, 380, 380, 380]}[len(self.art)]
        self.sizes = [round(size * (1.1 if thing["motion"] == "zoom" else 1)) for thing, size in zip(self.art, sizes)]
        for thing, size in zip(self.art, self.sizes):
            if thing["file"] not in looks:
                looks[thing["file"]] = Look(thing["file"], round(size * 1.25))
        self.looks = [looks[thing["file"]] for thing in self.art]

    def backdrop(self, top, bottom):
        """A little taller than the video, so that it can glide."""
        from PIL import Image, ImageChops, ImageDraw, ImageFilter
        high = self.high + 160
        ramp = Image.new("RGB", (1, 256))
        ramp.putdata([tuple(round(a + (b - a) * (y / 255) ** 1.15) for a, b in zip(top, bottom)) for y in range(256)])
        back = ramp.resize((self.wide, high), Image.BICUBIC).convert("RGBA")
        over = Image.new("RGBA", back.size)
        draw, dice, w = ImageDraw.Draw(over), self.dice, self.wide
        if self.place == "ocean":
            for _ in range(6):  # Light from above.
                x, broad = dice.randint(-100, w), dice.randint(50, 150)
                draw.polygon([(x, -20), (x + broad, -20), (x + broad * 3 - 260, high), (x - 420, high)],
                             fill=(190, 240, 255, 26))
            over = over.filter(ImageFilter.GaussianBlur(22))
            fade = Image.linear_gradient("L").resize(over.size).point(lambda v: max(0, 255 - v * 3 // 2))
            over.putalpha(ImageChops.multiply(over.getchannel("A"), fade))
            draw = ImageDraw.Draw(over)
            for x in range(-60, w + 60, 90):  # Sea bed.
                r = dice.randint(90, 200)
                draw.ellipse((x - r, high - r * 0.8, x + r, high + r), fill=(2, 14, 34, 255))
        elif self.place == "body":
            for _ in range(5):  # Vessels.
                y, thick = dice.randint(0, high), dice.randint(30, 90)
                points = [(x, y + 90 * math.sin(x / 210 + y)) for x in range(-40, w + 80, 40)]
                draw.line(points, fill=(200, 40, 56, 70), width=thick, joint="curve")
            over = over.filter(ImageFilter.GaussianBlur(9))
        elif self.place in ("nature", "desert", "ice"):
            shades = {"nature": ((60, 140, 74), (36, 102, 52)), "desert": ((216, 128, 66), (178, 88, 44)),
                      "ice": ((206, 230, 244), (178, 212, 234))}[self.place]
            for n, shade in enumerate(shades):  # Hills.
                y, broad, shift = high * (dice.uniform(0.70, 0.75) + 0.12 * n), dice.uniform(190, 330) + 60 * n, dice.uniform(0, 6)
                points = [(x, y + 70 * math.sin(x / broad + shift)) for x in range(-20, w + 60, 20)]
                draw.polygon(points + [(w + 40, high), (-20, high)], fill=(*shade, 255))
        elif self.place == "city":
            for n, shade in enumerate(((44, 38, 78), (20, 20, 46))):
                x = -30
                while x < w:
                    broad, tall = dice.randint(90, 190), dice.randint(300, 760) - 160 * n
                    draw.rectangle((x, high - tall, x + broad, high), fill=(*shade, 255))
                    for wx in range(x + 16, x + broad - 18, 34):
                        for wy in range(high - tall + 24, high, 52):
                            if n and dice.random() < 0.4:
                                draw.rectangle((wx, wy, wx + 14, wy + 22), fill=(255, 214, 130, 220))
                    x += broad + 8
        elif self.place == "night":
            draw.ellipse((w - 330, 170, w - 130, 370), fill=(244, 240, 214, 255))
        glow = Image.new("RGBA", (w // 8, high // 8))  # Soft light behind the main thing.
        middle, reach = self.high // 20, w // 26
        ImageDraw.Draw(glow).ellipse((w // 16 - reach, middle - reach, w // 16 + reach, middle + reach), fill=(255, 255, 255, 60))
        glow = glow.filter(ImageFilter.GaussianBlur(w // 50)).resize(back.size, Image.BICUBIC)
        return Image.alpha_composite(Image.alpha_composite(back, glow), over).convert("RGB")

    def bit(self, kind):
        """One drifting thing: [picture, x, y, speed, sway]."""
        from PIL import Image, ImageDraw, ImageFilter
        dice, near = self.dice, self.dice.random()
        r = round({"bubble": 8 + 30 * near, "cell": 34 + 60 * near, "star": 2 + 4 * near ** 3, "cloud": 150 + 130 * near,
                   "leaf": 12 + 14 * near, "ember": 3 + 8 * near, "snow": 4 + 10 * near, "dust": 5 + 22 * near}[kind])
        big, pic = 4 * r, Image.new("RGBA", (8 * r + 8, 8 * r + 8))  # Drawn large and made smaller, for smooth edges.
        draw, c = ImageDraw.Draw(pic), 4 * r + 4
        box = (c - big + 4, c - big + 4, c + big - 4, c + big - 4)
        if kind == "bubble":
            draw.ellipse(box, fill=(200, 240, 255, 36), outline=(225, 248, 255, 170), width=max(3, r // 3))
            draw.ellipse((c - big * 0.55, c - big * 0.6, c - big * 0.2, c - big * 0.25), fill=(255, 255, 255, 190))
        elif kind == "cell":
            flat = 0.55 + 0.4 * dice.random()
            draw.ellipse((box[0], c - big * flat, box[2], c + big * flat), fill=(206, 34, 48, 235))
            draw.ellipse((c - big * 0.5, c - big * flat * 0.45, c + big * 0.5, c + big * flat * 0.45), fill=(150, 16, 32, 235))
        elif kind == "cloud":
            for dx, dy, s in ((-0.5, 0.15, 0.42), (0, -0.05, 0.55), (0.5, 0.15, 0.4), (0, 0.25, 0.4)):
                draw.ellipse((c + big * (dx - s), c + big * (dy - s * 0.7), c + big * (dx + s), c + big * (dy + s * 0.7)),
                             fill=(255, 255, 255, 225))
        elif kind == "leaf":
            draw.ellipse((box[0], c - big * 0.45, box[2], c + big * 0.45), fill=(dice.randint(90, 230), 170, 60, 220))
        else:
            color = {"star": (255, 255, 240, 230), "ember": (255, dice.randint(120, 220), 60, 220),
                     "snow": (255, 255, 255, 220), "dust": (255, 240, 220, 50)}[kind]
            draw.ellipse(box, fill=color)
        pic = pic.resize((2 * r + 2, 2 * r + 2), Image.LANCZOS)
        if kind == "leaf":
            pic = pic.rotate(dice.randint(0, 180), Image.BICUBIC, expand=True)
        if kind in ("cell", "bubble") and near > 0.75:
            pic = pic.filter(ImageFilter.GaussianBlur(3))
        return [pic, dice.uniform(-60, self.wide), dice.uniform(-60, self.high), 0.4 + near, dice.uniform(0, 6)]

    def pose(self, n, t, part):
        """(x, y, scale, turn) of thing number n, t seconds after it came. Part goes from 0 to 1 over its time."""
        count, middle, motion = len(self.art), self.high * 0.40, self.art[n]["motion"]
        x = {1: [0.5], 2: [0.28, 0.72], 3: [0.27, 0.73, 0.5], 4: [0.5, 0.2, 0.5, 0.8]}[count][n] * self.wide
        y = middle + {3: (-230, -230, 200), 4: (-270, 190, 230, 190)}.get(count, (0, 0))[n]
        bob = math.sin(t * 2.1 + n * 1.7)
        scale, turn = ease_in(t / 0.35), 3 * bob
        y += 16 * bob
        if motion == "swim":  # In from one side, across, with a kick now and then.
            side = -1 if n % 2 == 0 else 1
            kick = math.sin(t * 2.6 + n)
            x += side * self.wide * (0.75 * (1 - min(1, t / 0.9)) ** 2 + 0.10 / count * math.cos(math.pi * part))
            y += (70 * math.sin(t * 1.5 + n) - 60 * part) / count
            scale, turn = 1 + 0.05 * kick, 9 * math.sin(t * 1.5 + n + 1)
        elif motion == "beat":
            scale, turn = scale * (1 + 0.13 * beat(t)), 0
        elif motion == "fall":
            drop = min(1, t / 0.6)
            y -= (1 - drop ** 2) * self.high * 0.7
            scale, turn = 1 + 0.08 * math.sin(max(0, t - 0.6) * 12) * math.exp(-3 * max(0, t - 0.6)), 4 * bob
        elif motion == "zoom":
            scale *= (0.55 + 0.45 * part ** 0.8)
        elif motion == "shake":
            x, turn = x + 14 * math.sin(t * 38), 5 * math.sin(t * 31)
        elif motion == "spin":
            turn = -200 * t * max(0.15, 1 - part)
        return x, y, scale, turn

    def draw(self, number):
        from PIL import Image
        t, part = number / self.rate, number / max(1, self.frames - 1)
        glide = round(160 * part)
        picture = self.back.crop((0, glide, self.wide, glide + self.high))
        for bit in self.bits:
            pic, x, y, speed, sway = bit
            room = pic.width
            x = (x + self.drift[0] * speed * number + room) % (self.wide + 2 * room) - room
            y = (y + self.drift[1] * speed * number + room) % (self.high + 2 * room) - room
            picture.paste(pic, (round(x + 10 * math.sin(t * 1.3 + sway)), round(y)), pic)
        for n, (made, look) in enumerate(zip(self.art, self.looks)):
            since, end, stop = t - made["from"], self.frames / self.rate, made.get("stop")
            if since < 0:
                continue
            gone = 0 if stop is None else min(1, max(0, (t - stop) / 0.5))  # From alive to gray and still.
            x, y, scale, turn = self.pose(n, since if not gone else stop - made["from"], since / max(0.1, end - made["from"]))
            if gone:
                scale += (0.92 - scale) * gone
            if scale <= 0.03:
                continue
            thing = look.at(t if not gone else stop, max(2, round(self.sizes[n] * scale)))
            if made.get("blue"):
                thing = bluer(thing)
            if gone:
                thing = Image.blend(thing, thing.convert("LA").convert("RGBA"), gone)
            if abs(turn) > 0.3:
                thing = thing.rotate(turn, Image.BICUBIC)
            picture.paste(thing, (round(x - thing.width / 2), round(y - thing.height / 2)), thing)
        return picture.tobytes()


def main(addon, job, ffmpeg, out):
    sys.path.insert(0, addon)
    job = json.loads(Path(job).read_text(encoding="utf-8"))
    for number, scene in enumerate(job["scenes"]):
        drawn = Scene(job, scene, random.Random(job.get("seed", 0) + number))
        with open(Path(out) / "scene.log", "w+", encoding="utf-8", errors="replace") as log:
            film = subprocess.Popen(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                 "-s", f"{job['wide']}x{job['high']}", "-r", str(job["rate"]), "-i", "-", "-an", "-c:v", "libx264",
                 "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-video_track_timescale", "15360",
                 str(Path(out) / scene["file"])  # A full path stays as it is.
                 ], stdin=subprocess.PIPE, stdout=log, stderr=log)
            try:
                for frame in range(scene["frames"]):
                    film.stdin.write(drawn.draw(frame))
                film.stdin.close()
            except OSError:
                pass  # It stopped; the reason is in the log.
            if film.wait():
                log.seek(0)
                sys.exit(f"A scene could not be saved: {log.read()[-400:]}")


if __name__ == "__main__":
    main(*sys.argv[1:])
