"""Decides what is heard in a video, and when. sound_worker.py makes the sounds."""
import collections

MUSIC = {"calm": "ocean space sky nature night ice desert", "curious": "body city plain", "upbeat": "", "tense": "fire"}
EVERY = 1 / 1.15  # Seconds between two heartbeats, as scene_worker.py draws them.


def mood(scenes):
    """The music that fits what is shown."""
    places = collections.Counter(s["place"] if isinstance(s, dict) else "plain" for s in scenes)
    most = places.most_common(1)[0][0]
    return next(name for name, fits in MUSIC.items() if most in fits.split())


def cues(scenes, starts, end):
    """What happens when: ([[kind, from, lasts, number]], [[place, from, to]]). `starts` are the
    times at which the scenes begin. Not everything makes a sound; that would only be noise."""
    found, places = [], []
    for number, (scene, start, to) in enumerate(zip(scenes, starts, [*starts[1:], end])):
        place = scene["place"] if isinstance(scene, dict) else "plain"
        if places and places[-1][0] == place:
            places[-1][2] = to
        else:
            if number:
                found.append(["cut", start, 0, 0])
            places.append([place, start, to])
        if not isinstance(scene, dict):
            continue
        heart = pops = 0
        for thing in scene["art"]:
            comes, stop, motion = start + thing["from"], thing.get("stop"), thing["motion"]
            if motion in ("beat", "pop"):
                found.append(["pop", comes, 0, pops])
                pops += 1
            elif not any(kind == motion and since >= start for kind, since, *_ in found):
                found.append([motion, comes, 0, 0])
            if motion == "beat" and not heart:  # One heart is heard, however many there are.
                heart, last = 1, min(to, start + stop if stop else to)
                while comes + 0.45 < last:
                    found.append(["beat", comes, 0, 0])
                    comes += EVERY
            if stop:
                found.append(["stop", start + stop, 0, 0])
    return found, places
