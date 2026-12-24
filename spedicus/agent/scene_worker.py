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
# What flies up when something lands: the bit, how many, how hard, how fast it comes down again.
BURSTS = {"ocean": ("bubble", 14, 620, -500), "body": ("cell", 8, 560, 0), "space": ("star", 26, 760, 0),
          "sky": ("puff", 12, 560, 260), "nature": ("leaf", 18, 760, 900), "night": ("star", 22, 700, 500),
          "fire": ("ember", 26, 760, -500), "ice": ("snow", 26, 720, 1100), "desert": ("puff", 14, 620, 420),
          "city": ("spark", 22, 780, 900), "plain": ("spark", 24, 780, 500)}
# Who lives there and passes by.
PASSERS = {"ocean": ("fish", 7), "sky": ("bird", 6), "nature": ("bird", 4), "desert": ("weed", 2), "city": ("car", 4),
           "night": ("meteor", 2), "space": ("meteor", 3), "ice": ("bird", 3)}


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
        self.layers = []  # [picture, depth, y]: hills and houses that glide past, near ones faster, and jump at a thump.
        self.back = self.backdrop(top, bottom)
        self.bits = [self.bit(kind) for _ in range(count)]
        self.flakes = [self.bit(BURSTS[self.place][0])[0] for _ in range(6)]
        self.side = dice.choice((-1, 1))
        if scene.get("blue"):
            self.back, self.bits = bluer(self.back), [[bluer(pic), *more] for pic, *more in self.bits]
            self.layers = [[bluer(pic), *more] for pic, *more in self.layers]
            self.flakes = [bluer(pic) for pic in self.flakes]
        self.passers = [self.passer(n) for n in range(PASSERS.get(self.place, ("", 0))[1])]
        self.blades = [(x, dice.uniform(70, 190), dice.uniform(0, 6), dice.uniform(-8, 8))
                       for x in range(-20, self.wide + 40, 26 if self.place == "nature" else 90)]
        self.art, looks = scene["art"][:4], {}
        sizes = {0: [], 1: [800], 2: [520] * 2, 3: [450] * 3, 4: [560, 380, 380, 380]}[len(self.art)]
        self.sizes = [round(size * (1.1 if thing["motion"] == "zoom" else 1)) for thing, size in zip(self.art, sizes)]
        for thing, size in zip(self.art, self.sizes):
            if thing["file"] not in looks:
                looks[thing["file"]] = Look(thing["file"], round(size * 1.25))
        self.looks = [looks[thing["file"]] for thing in self.art]
        self.hits = []  # (when, where, how hard, which way things fly): the background answers each of them.
        for n, thing in enumerate(self.art):
            when = thing["from"] + (0.55 if thing["motion"] == "fall" else 0.2)
            x, y, _, _ = self.pose(n, 0.7, 0.2)
            self.hits.append((when, x, y + (0.38 * self.sizes[n] if thing["motion"] != "swim" else 0),
                              1.5 if thing["motion"] == "fall" else 1, dice.random()))
            if thing["motion"] in ("shake", "beat"):  # These keep going, and so does what is around them.
                step, again = (1.1 if thing["motion"] == "shake" else 1 / 1.15), when
                while n == 0 and (again := again + step) < self.frames / self.rate - 0.2:
                    self.hits.append((again, x, y + 0.38 * self.sizes[n], 0.6, dice.random()))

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
                layer = Image.new("RGBA", (w + 480, high - round(y) + 400))
                points = [(x, 300 + 70 * math.sin(x / broad + shift)) for x in range(-20, w + 520, 20)]
                pen = ImageDraw.Draw(layer)
                pen.polygon(points + [(w + 500, high), (-20, high)], fill=(*shade, 255))
                for _ in range(9 if n == 0 else 5):  # Something stands on the hills.
                    x, tall = dice.randint(0, w + 480), dice.randint(80, 140) * (1 + 0.4 * n)
                    foot, dark = 305 + 70 * math.sin(x / broad + shift), tuple(round(c * 0.8) for c in shade)
                    if self.place == "desert":
                        pen.rounded_rectangle((x - tall * 0.1, foot - tall, x + tall * 0.1, foot + 9), tall * 0.1, fill=(*dark, 255))
                        for way in (-1, 1):
                            a, b = sorted((x, x + way * tall * 0.36))
                            pen.rounded_rectangle((a, foot - tall * 0.5, b, foot - tall * 0.36), 6, fill=(*dark, 255))
                            pen.rounded_rectangle((x + way * tall * 0.36 - tall * 0.07, foot - tall * 0.8, x + way * tall * 0.36 + tall * 0.07,
                                                   foot - tall * 0.36), tall * 0.07, fill=(*dark, 255))
                    else:
                        pen.rectangle((x - 5, foot - tall * 0.4, x + 5, foot + 9), fill=(92, 70, 50, 255))
                        for up in (0.25, 0.5, 0.75):
                            pen.polygon([(x - tall * 0.42 * (1.15 - up), foot - tall * up), (x, foot - tall * (up + 0.45)),
                                         (x + tall * 0.42 * (1.15 - up), foot - tall * up)], fill=(*dark, 255))
                self.layers.append([layer, 0.45 + 0.55 * n, round(y) - 300])
        elif self.place == "city":
            for n, shade in enumerate(((44, 38, 78), (20, 20, 46))):
                x, layer = -30, Image.new("RGBA", (w + 480, 900))
                other = Image.new("RGBA", layer.size)  # The same houses with other windows lit.
                pens = ImageDraw.Draw(layer), ImageDraw.Draw(other)
                while x < w + 480:
                    broad, tall = dice.randint(90, 190), dice.randint(300, 760) - 160 * n
                    for pen in pens:
                        pen.rectangle((x, 800 - tall, x + broad, 900), fill=(*shade, 255))
                        for wx in range(x + 16, x + broad - 18, 34):
                            for wy in range(824 - tall, 900, 52):
                                if n and dice.random() < 0.4:
                                    pen.rectangle((wx, wy, wx + 14, wy + 22), fill=(255, 214, 130, 255))
                    x += broad + 8
                self.layers.append([layer, 0.45 + 0.55 * n, high - 800, other])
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
        r = round({"puff": 26 + 40 * near, "spark": 5 + 9 * near, "bubble": 8 + 30 * near, "cell": 34 + 60 * near, "star": 2 + 4 * near ** 3, "cloud": 150 + 130 * near,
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
            color = {"puff": (255, 255, 255, 120) if self.place == "sky" else (250, 214, 160, 120),
                     "spark": dice.choice(((255, 214, 90, 235), (255, 120, 150, 235), (120, 220, 255, 235))), "star": (255, 255, 240, 230), "ember": (255, dice.randint(120, 220), 60, 220),
                     "snow": (255, 255, 255, 220), "dust": (255, 240, 220, 50)}[kind]
            draw.ellipse(box, fill=color)
        pic = pic.resize((2 * r + 2, 2 * r + 2), Image.LANCZOS)
        if kind == "leaf":
            pic = pic.rotate(dice.randint(0, 180), Image.BICUBIC, expand=True)
        if kind in ("cell", "bubble") and near > 0.75:
            pic = pic.filter(ImageFilter.GaussianBlur(3))
        return [pic, dice.uniform(-60, self.wide), dice.uniform(-60, self.high), 0.4 + near, dice.uniform(0, 6)]

    def passer(self, number):
        """One that lives there: [pictures, x, y, speed]. It flaps, rolls or drives by, and flees from a thump."""
        from PIL import Image, ImageDraw
        kind, dice, looks, tint = PASSERS[self.place][0], self.dice, [], self.dice.randint(-20, 20)
        size = {"fish": 70, "bird": 62, "weed": 110, "car": 150, "meteor": 150}[kind] * dice.uniform(0.8, 1.25)
        body = dice.choice(((235, 70, 80), (250, 190, 60), (80, 170, 240), (240, 240, 245)))
        for step in range(8):
            wave, pic = math.sin(step * math.pi / 4), Image.new("RGBA", (400, 400))
            draw = ImageDraw.Draw(pic)
            if kind == "fish":
                ink = (20 + tint + 20, 90 + tint, 130 + tint, 255)
                draw.ellipse((90, 130, 330, 270), fill=ink)
                draw.polygon([(120, 200), (20, 120 + 40 * wave), (20, 280 + 40 * wave)], fill=ink)
                draw.ellipse((272, 172, 296, 196), fill=(220, 240, 250, 255))
            elif kind == "bird":
                for way in (-1, 1):
                    draw.line([(200, 220), (200 + way * 90, 170 - 70 * wave), (200 + way * 180, 210 + 60 * wave)],
                              fill=(44, 52, 74, 255), width=24, joint="curve")
            elif kind == "weed":
                for n in range(9):
                    turn = n * 0.7 + step * math.pi / 4
                    r = 60 + 13 * n
                    draw.arc((200 - r, 200 - r * 0.9, 200 + r, 200 + r * 0.9), math.degrees(turn), math.degrees(turn) + 250,
                             fill=(122, 78, 40, 255), width=11)
            elif kind == "car":
                draw.rounded_rectangle((20, 180, 380, 280), 36, fill=(*body, 255))
                draw.polygon([(90, 190), (135, 112), (265, 112), (320, 190)], fill=(*body, 255))
                draw.polygon([(118, 184), (148, 130), (252, 130), (288, 184)], fill=(190, 226, 246, 255))
                draw.ellipse((352, 200, 380, 232), fill=(255, 246, 180, 255))
                for x in (105, 295):
                    draw.ellipse((x - 38, 242, x + 38, 318), fill=(24, 24, 32, 255))
                    spin = step * math.pi / 8
                    draw.line([(x - 22 * math.cos(spin), 280 - 22 * math.sin(spin)), (x + 22 * math.cos(spin), 280 + 22 * math.sin(spin))],
                              fill=(200, 200, 210, 255), width=9)
            else:
                for n in range(24):
                    draw.line([(390 - 15 * n, 200), (374 - 15 * n, 200)], fill=(255, 255, 235, 250 - 10 * n), width=max(2, 15 - n // 2))
            looks.append(pic.resize((round(size), round(size)), Image.LANCZOS))
        low, tall = {"fish": (0.10, 0.62), "bird": (0.05, 0.16), "weed": (0.86, 0.90), "car": (0.905, 0.93), "meteor": (0.04, 0.3)}[kind]
        way = (1 if number % 2 else -1) if kind in ("car", "fish") else self.side
        if way < 0:
            looks = [pic.transpose(Image.FLIP_LEFT_RIGHT) for pic in looks]
        if kind == "meteor":
            looks = [pic.rotate(-28 * way, Image.BICUBIC) for pic in looks]
        speed = {"fish": 150, "bird": 190, "weed": 330, "car": 420, "meteor": 1150}[kind] * dice.uniform(0.8, 1.3)
        return [looks, dice.uniform(0, 1), dice.uniform(low, tall) * self.high, speed * way, kind]

    def jolt(self, t):
        """How far the ground is up from its place, from -1 to about 1.5: a quick bounce after each thump."""
        return sum(hard * math.exp(-6 * (t - when)) * math.cos(20 * (t - when)) for when, _, _, hard, _ in self.hits if 0 <= t - when < 1)

    def pushed(self, x, y, t, much=1):
        """How far something at x, y is moved: it goes round the things, and a thump throws it outward."""
        dx = dy = 0
        for tx, ty, room in self.now:
            ax, ay = x - tx, y - ty
            far = math.hypot(ax, ay) + 1
            if far < room * 2:
                push = room * 0.75 * (1 - far / (room * 2)) ** 2
                dx, dy = dx + ax / far * push, dy + ay / far * push
        for when, hx, hy, hard, _ in self.hits:
            since = t - when
            if 0 <= since < 1.6:
                ax, ay = x - hx, y - hy
                far = math.hypot(ax, ay) + 1
                late = since - far / 2600  # The wave needs time to get there.
                if late > 0:
                    push = 170 * hard * much * math.exp(-far / 800) * math.sin(min(1, late / 1.2) * math.pi) * math.exp(-1.2 * late)
                    dx, dy = dx + ax / far * push, dy + ay / far * push
        return dx, dy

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
        glide, jolt = round(160 * part), self.jolt(t)
        picture = self.back.crop((0, glide, self.wide, glide + self.high))
        self.now = []
        for n, made in enumerate(self.art):
            if t >= made["from"]:
                x, y, scale, _ = self.pose(n, t - made["from"], (t - made["from"]) / max(0.1, self.frames / self.rate - made["from"]))
                self.now.append((x, y, self.sizes[n] * scale * 0.5))
        self.behind(picture, t, part, glide, jolt)
        for bit in self.bits:
            pic, x, y, speed, sway = bit
            room = pic.width
            x = (x + self.drift[0] * speed * number + room) % (self.wide + 2 * room) - room
            y = (y + self.drift[1] * speed * number + room) % (self.high + 2 * room) - room
            dx, dy = self.pushed(x + room / 2, y + room / 2, t)
            picture.paste(pic, (round(x + dx + 10 * math.sin(t * 1.3 + sway)), round(y + dy)), pic)
        self.burst(picture, t)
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

    def behind(self, picture, t, part, glide, jolt):
        """Everything of the place that moves: hills or houses, who lives there, grass, flames, light."""
        from PIL import Image, ImageDraw
        kinds = [passer for passer in self.passers if passer[4] not in ("car", "weed")]
        for looks, start, y, speed, kind in kinds:
            self.pass_by(picture, looks, start, y, speed, kind, t)
        for layer, depth, y, *other in self.layers:
            across = round(-240 + self.side * 200 * depth * (part - 0.5) * min(1.6, self.frames / self.rate / 3))
            lit = other[0] if other and sum(1 for hit in self.hits if t >= hit[0]) % 2 else layer  # Windows go on and off.
            picture.paste(lit, (across, round(y - glide * depth - 34 * jolt * depth)), lit)
        draw = ImageDraw.Draw(picture, "RGBA")
        wide, high = self.wide, self.high
        gust = sum(hard * math.exp(-2.2 * (t - when)) * math.sin(9 * (t - when)) for when, _, _, hard, _ in self.hits if t >= when)
        if self.place == "nature":
            for x, tall, sway, lean in self.blades:
                tip = x + lean + tall * (0.16 * math.sin(t * 1.8 + sway * 0.3 + x / 260) + 0.45 * gust)
                draw.polygon([(x - 15, high), (x + 15, high), (tip, high - tall - 30)], fill=(30, 104 + round(tall / 5), 50, 255))
        elif self.place == "ocean":
            for x, tall, sway, lean in self.blades:
                stem = [(x + (k / 7) ** 1.4 * 60 * (math.sin(t * 1.5 + sway + k * 0.55) + 0.9 * gust), high - 20 - tall * 2.1 * k / 7) for k in range(8)]
                draw.line(stem, fill=(10, 92, 84, 255), width=22, joint="curve")
        elif self.place == "fire":
            for x, tall, sway, _ in self.blades:
                for wider, color in ((1, (255, 96, 20, 235)), (0.6, (255, 190, 50, 245))):
                    top = tall * wider * (1.5 + 0.5 * math.sin(t * 9 + sway) + 1.3 * abs(jolt))
                    lean = 26 * math.sin(t * 6 + sway * 2)
                    draw.polygon([(x - 78 * wider, high), (x + 78 * wider, high), (x + 34 * wider + lean / 2, high - top * 0.6),
                                  (x + lean, high - top - 40), (x - 40 * wider + lean / 2, high - top * 0.5)], fill=color)
        elif self.place == "city":
            draw.rectangle((0, high * 0.945 - 14 * jolt, wide, high), fill=(30, 30, 44, 255))
            for n in range(8):
                x = (n * 180 - self.side * t * 60) % (wide + 180) - 120
                draw.rectangle((x, high * 0.972 - 14 * jolt, x + 90, high * 0.977 - 14 * jolt), fill=(220, 214, 170, 255))
        elif self.place == "plain":  # Rays that turn slowly, and rings that a thump sends out.
            for n in range(12):
                turn = n * math.pi / 6 + t * 0.22 * self.side
                spread = 0.13 + 0.05 * max(0, jolt)
                draw.polygon([(wide / 2, high * 0.4)] + [(wide / 2 + 1700 * math.cos(turn + k), high * 0.4 + 1700 * math.sin(turn + k))
                                                         for k in (-spread, spread)], fill=(150, 120, 255, 20 + round(16 * max(0, min(1, jolt)))))
        if self.place in ("plain", "ocean", "space", "night", "body"):
            for when, x, y, hard, _ in self.hits:
                since = t - when
                if 0 <= since < 0.9:
                    r, faint = 200 + 1500 * since, round(110 * hard ** 0.5 * (1 - since / 0.9) ** 2)
                    y = y if self.place != "plain" else high * 0.4
                    draw.ellipse((x - r, y - r, x + r, y + r), outline=(255, 255, 255, faint), width=max(2, round(26 * (1 - since))))
        for looks, start, y, speed, kind in self.passers:
            if kind in ("car", "weed"):
                self.pass_by(picture, looks, start, y, speed, kind, t)

    def pass_by(self, picture, looks, start, y, speed, kind, t):
        road = self.wide + 700
        x = (start * road + speed * t) % road - 350
        dx, dy = (0, 0) if kind == "meteor" else self.pushed(x, y, t, 2.2)
        if kind == "weed":
            dx, dy = 0, -abs(130 * math.sin(t * 4.2 + start * 9)) - 60 * abs(self.jolt(t))
        elif kind == "car":  # It jumps with the road.
            dx, dy = 0, -46 * max(0, self.jolt(t))
        elif kind == "bird":
            dy = min(0, dy) - 60 * math.sin(t * 1.1 + start * 7) - 90 * max(0, self.jolt(t))
        elif kind == "meteor":
            y, dx = y + abs(x + 350) * 0.5 if speed > 0 else y + abs(self.wide + 350 - x) * 0.5, 0
        pic = looks[int(t * (22 if kind == "weed" else 13) + start * 8) % 8]
        picture.paste(pic, (round(x + dx - pic.width / 2), round(y + dy - pic.height / 2)), pic)

    def burst(self, picture, t):
        """What a thump throws up."""
        kind, many, fast, down = BURSTS[self.place]
        for when, hx, hy, hard, luck in self.hits:
            since = t - when
            if not 0 <= since < 1.15:
                continue
            dice = random.Random(luck)
            for n in range(round(many * min(1.4, hard))):
                turn = dice.uniform(0, 2 * math.pi) if down <= 0 else dice.uniform(-math.pi * 1.05, math.pi * 0.05)
                speed, pic = fast * dice.uniform(0.45, 1.2) * hard ** 0.5, self.flakes[n % len(self.flakes)]
                far = speed * (1 - math.exp(-2.6 * since)) / 1.7 + 60
                size = round(pic.width * (1.25 - since / 1.15) * (1 + since if kind == "puff" else 1))
                if size < 3:
                    continue
                shown = pic.resize((size, max(2, round(pic.height * size / pic.width))))
                x, y = hx + far * math.cos(turn), hy + 0.8 * far * math.sin(turn) + down * since * since / 2
                picture.paste(shown, (round(x - size / 2), round(y - size / 2)), shown)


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
