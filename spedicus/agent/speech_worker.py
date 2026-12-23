"""Speak sentences as they come in: python speech_worker.py ADDON_FOLDER

Each line of input is JSON: {"text": ..., "voice": ..., "speed": ..., and any of the effects below}.
The answer is a line of JSON, {"size": bytes} or {"error": ...}, and then a WAV file of that size.
It ends when its input does.
"""
import io
import json
import sys
import wave
from pathlib import Path

LANGUAGES = {"a": "en-us", "b": "en-gb"}
LOUD = 0.11  # How loud every voice is on average, so that they all sound equally loud.


def bend(np, sound, rate, pitch=1, shaky=0):
    """Higher (above 1) or lower, as if the tape ran faster or slower. A shaky voice wavers a little around that."""
    steps = pitch * (1 + shaky * np.sin(2 * np.pi * 5.2 * np.arange(int(len(sound) / pitch)) / rate))
    return np.interp(np.cumsum(steps), np.arange(len(sound)), sound, right=0)


def metal(np, sound, rate, amount):
    """The ring of a small metal box: every sound comes back a few times, 1/130 of a second apart."""
    gap = rate // 130
    out = np.concatenate([sound, np.zeros(gap * 6)])
    for start in range(gap, len(out), gap):
        piece = out[start:start + gap]
        piece += amount * out[start - gap:start][:len(piece)]
    return out


def shade(np, sound, rate, low=1, high=1):
    """Make the low part (below about 250 Hz) and the high part (above about 3000 Hz) stronger or weaker."""
    tones = np.fft.rfftfreq(len(sound), 1 / rate)
    gain = 1 + (low - 1) / (1 + (tones / 250) ** 4) + (high - 1) / (1 + (3000 / np.maximum(tones, 1)) ** 4)
    return np.fft.irfft(np.fft.rfft(sound) * gain, len(sound))


def level(np, sound, rate):
    """The same loudness for every voice, without ever clipping."""
    frame = rate // 50
    parts = np.sqrt([np.mean(sound[i:i + frame] ** 2) for i in range(0, max(1, len(sound) - frame), frame)])
    spoken = parts[parts > parts.max() * 0.1]
    sound = sound * (LOUD / max(np.sqrt(np.mean(spoken ** 2)), 1e-6))
    over = np.abs(sound) > 0.6  # Round the peaks off.
    sound[over] = np.sign(sound[over]) * (0.6 + 0.35 * np.tanh((np.abs(sound[over]) - 0.6) / 0.35))
    return sound


def play(np, sound, rate, job):
    """Turn a plain voice into the character."""
    loud = np.flatnonzero(np.abs(sound) > 0.01)
    if not len(loud):
        raise ValueError("Nothing could be spoken.")
    sound = sound[max(0, loud[0] - rate // 50):loud[-1] + rate // 20].astype("float64")
    pitch, shaky = job.get("pitch", 1), job.get("shaky", 0)
    if pitch != 1 or shaky:
        sound = bend(np, sound, rate, pitch, shaky)
    if job.get("rough"):  # Pushed too hard through a small speaker.
        sound = np.tanh(sound / max(np.abs(sound).max(), 1e-6) * job["rough"])
    if job.get("metal"):
        sound = metal(np, sound, rate, job["metal"])
    if job.get("low") or job.get("high"):
        sound = shade(np, sound, rate, job.get("low", 1), job.get("high", 1))
    return np.concatenate([level(np, sound, rate), np.zeros(rate // 10)])


def main(addon):
    answer, sys.stdout = sys.stdout.buffer, sys.stderr  # Nothing else may write between the answers.
    sys.path.insert(0, addon)
    kokoro = None
    for line in sys.stdin.buffer:
        file = io.BytesIO()
        try:
            job = json.loads(line)
            import numpy as np
            if not kokoro:
                from kokoro_onnx import Kokoro
                kokoro = Kokoro(str(Path(addon) / "kokoro-v1.0.int8.onnx"), str(Path(addon) / "voices-v1.0.bin"))
            # A voice that is made higher afterwards also gets faster, so it is spoken slower first.
            speed = min(2, max(0.5, job.get("speed", 1) / job.get("pitch", 1)))
            sound, rate = kokoro.create(job["text"], voice=job["voice"], speed=speed, lang=LANGUAGES[job["voice"][0]])
            sound = play(np, sound, rate, job)
            with wave.open(file, "wb") as out:
                out.setnchannels(1), out.setsampwidth(2), out.setframerate(rate)
                out.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
            head = {"size": file.tell()}
        except Exception as exc:
            file, head = io.BytesIO(), {"error": f"{type(exc).__name__}: {exc}"}
        answer.write(json.dumps(head).encode() + b"\n" + file.getvalue())
        answer.flush()


if __name__ == "__main__":
    main(*sys.argv[1:])
