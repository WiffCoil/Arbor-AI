"""Make spedicus/agent/models.json.gz, the list of 3D models for Spedicus's world.

It keeps the small, openly licensed and best-liked ones of Objaverse. First download the 160 files of
https://huggingface.co/datasets/allenai/objaverse/tree/main/metadata (550 MB) into a folder, then run
python scripts/models.py FOLDER spedicus/agent/models.json.gz 25000
"""
import collections
import glob
import gzip
import json
import multiprocessing
import re
import sys

BAD = re.compile(r"nsfw|nude|naked|sex|porn|hentai|erotic|boob|breast|butt\b|ass\b|penis|vagina|bikini|lingerie|fetish|gore|corpse|dead body|suicide|nazi|hitler|swastika|"
                 r"rape|blood|torture|genital|anatom|surgery|tumor|cancer|fuck|shit|dick|18\+|thicc|waifu|stripper|isis|terror", re.I)


def one(path):
    """What can be used from one of the files."""
    out = []
    n = path[-11:-8]
    for d in json.load(gzip.open(path)).values():
        glb = (d.get("archives") or {}).get("glb") or {}
        name = " ".join((d["name"] or "").replace("_", " ").split())[:50]
        tags = [t["name"].replace("_", " ").replace("-", " ").lower() for t in d.get("tags") or []]
        if (d.get("license") not in ("by", "cc0") or d.get("isAgeRestricted") or not 3000 < (glb.get("size") or 0) < 4_000_000
                or not 12 < (d.get("faceCount") or 0) <= 40000 or (glb.get("textureMaxResolution") or 0) > 2048
                or not re.search(r"[A-Za-z]{3}", name) or not name.isascii() or BAD.search(name + " " + " ".join(tags))
                or BAD.search((d.get("description") or "")[:500])
                or any(c["name"] in ("people",) for c in d.get("categories") or [])):
            continue
        own = set(re.findall(r"\w+", name.lower()))
        tags = [t for t in dict.fromkeys(tags) if t.isascii() and 2 < len(t) < 20 and t not in own and not re.search(
            r"blender|sketchfab|maya|lowpoly|low poly|3d|game|asset|model|substance|unity|unreal|zbrush|render|free|download|cycles|challenge|pbr|magica|max\b", t)][:6]
        user = d.get("user") or {}
        out.append((d.get("likeCount") or 0, d["uid"], int(n), name, " ".join(tags), " ".join((user.get("displayName") or user.get("username") or "").split())[:40], int(d["license"] == "by")))
    return out


if __name__ == "__main__":
    with multiprocessing.Pool(4) as pool:
        rows = [r for part in pool.imap_unordered(one, sorted(glob.glob(sys.argv[1] + "/*.json.gz")), 4) for r in part]
    rows.sort(key=lambda r: (-r[0], r[1]))
    seen, kept = collections.Counter(), []
    for r in rows:  # Not fifty of the same name.
        if seen[r[3].lower()] < 4:
            seen[r[3].lower()] += 1
            kept.append(list(r[1:]))
    kept = kept[:int(sys.argv[3])]
    raw = json.dumps(kept, ensure_ascii=True, separators=(",", ":")).encode()
    with open(sys.argv[2], "wb") as file:
        file.write(gzip.compress(raw, 9, mtime=0))
    print(f"Kept {len(kept)}.")
