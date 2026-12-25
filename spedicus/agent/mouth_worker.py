"""Speaks for as long as someone talks with Spedicus: python mouth_worker.py ADDON_FOLDER

It reads a job per line, as JSON: {"text", "mix": {voice: share}, "speed", "pitch", "soft", "file"}, writes the sound to the file,
and answers with a line of JSON.
"""
import json
import re
import sys

import voice_worker

# Seconds of silence after a sentence, by how it ends. People take a breath, and longer after a thought that trails off.
BREATHS = {"…": 0.5, "?": 0.38, "!": 0.3, ".": 0.32, ",": 0.12, ":": 0.25}

# The little sounds that people make, which would be read as "hem" or spelled out as "M, H, M": how they are written, how they sound.
SOUNDS = [(r"h+m+", "hmmm"), (r"m+h+m+", "mmˈhm"), (r"m{2,}", "hmmm"), (r"a+w{2,}", "ˈɔː"), (r"p+f{2,}t?", "pʃː")]


def human(text, phonemize):
    """The sounds of a sentence, with those of people in it."""
    found = ""
    for part in re.split(r"(\b(?:" + "|".join(how for how, _ in SOUNDS) + r")\b)", text, flags=re.I):
        sound = next((sound for how, sound in SOUNDS if re.fullmatch(how, part, re.I)), None)
        found += sound or (re.match(r"\s*", part)[0] + phonemize(part).strip() + re.search(r"\s*$", part)[0] if re.search(r"\w", part) else part)
    return found


def sentences(text):
    """[(sentence, how much faster than usual, silence after it)]"""
    text = re.sub(r"\.{3,}", "…", " ".join(text.split()))
    found = []
    for part in re.findall(r"[^.!?…]+(?:[.!?…]+[\"'”’)]*|$)|[.!?…]+", re.sub(r"(?<=\d)\.(?=\d)", "\0", text)):
        part = part.replace("\0", ".").strip()
        if not re.search(r"\w", part):
            continue
        count, end = len(part.split()), (re.findall(r"[.!?…:,]", part[-3:]) or ["."])[-1]
        # A thought that trails off gets slower, something exciting faster, and a long sentence is hurried through a little.
        pace = 0.9 if end == "…" else 1.05 if end == "!" else 1.04 if count > 18 else 0.94 if count < 3 else 1
        found.append((part, pace, BREATHS[end]))
    return found


def soften(sound, rate, how, np):
    """Take the edge off: less of what hisses and rings above 3500 Hz, a little more warmth below 250 Hz."""
    freq = np.fft.rfft(sound)
    high = np.fft.rfftfreq(len(sound), 1 / rate)
    cut = 1 - how * 0.65 / (1 + (3500 / np.maximum(high, 1)) ** 4)
    warm = 1 + how * 0.25 / (1 + (high / 250) ** 4)
    return np.fft.irfft(freq * cut * warm, len(sound))


def speak(kokoro, job, np):
    mix, rate, pieces = job["mix"], 24000, []
    british = next(iter(mix)).startswith("b")
    style = sum(kokoro.get_voice_style(name) * share for name, share in mix.items())
    for text, pace, breath in sentences(job["text"]):
        sounds = human(text, lambda part: kokoro.tokenizer.phonemize(part, "en-gb" if british else "en-us"))
        sound, rate = kokoro.create(sounds, voice=style, speed=job["speed"] * pace / job["pitch"], is_phonemes=True)
        if job["pitch"] != 1:  # Played faster it is higher; it was spoken slower to make up for that.
            sound = np.interp(np.arange(0, len(sound) - 1, job["pitch"]), np.arange(len(sound)), sound)
        loud = np.flatnonzero(np.abs(sound) > 0.01)
        if not len(loud):
            continue
        sound = np.array(sound[max(0, loud[0] - rate // 40):loud[-1] + rate // 12], dtype=float)
        edge = min(len(sound) // 2, rate // 80)
        sound[:edge] *= np.linspace(0, 1, edge)
        sound[-edge:] *= np.linspace(1, 0, edge)
        pieces += [sound, np.zeros(int(breath * rate))]
    if not pieces:
        return np.zeros(rate // 10), rate
    sound = soften(np.concatenate(pieces), rate, job["soft"], np)
    return sound * min(1, 0.6 / max(1e-6, np.abs(sound).max())), rate


def main():
    kokoro = voice_worker.load(sys.argv[1])
    import numpy as np
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            job = json.loads(line)
            sound, rate = speak(kokoro, job, np)
            voice_worker.save(job["file"], sound, rate, np)
            print(json.dumps({"lasts": len(sound) / rate}), flush=True)
        except Exception as exc:
            print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}), flush=True)


if __name__ == "__main__":
    main()
