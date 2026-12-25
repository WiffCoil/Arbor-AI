"""Draw a cartoon: python stage_worker.py ADDON_FOLDER JOB_FILE FFMPEG OUT_FOLDER

The drawing is done by stage/play.js in a small browser without a window, which gets one page from
this program and nothing from the internet. The job is JSON: {"book": {name: shapes}, "shots": [...],
"timeline": [{"start", "end", "words"}], "rate"} and either "stills": [frame numbers], which makes
still-NUMBER.jpg, or "parts": how many browsers draw at once, which makes part0.mp4 and so on. With
{"sheets": [shapes]} it draws those things alone: sheet-NUMBER.jpg.
"""
import json
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

STAGE = Path(__file__).with_name("stage")
FILES = {"index.html": "text/html", **dict.fromkeys(("stage.js", "rooms.js", "play.js", "three.js", "solid.js", "things.js", "world.js", "act.js"), "text/javascript")}
# How the browser reaches the graphics card for solid films. Where that fails, it draws them without one, which takes longer.
CARD = {"win32": ["--enable-gpu", "--use-angle=d3d11"], "darwin": ["--enable-gpu", "--use-angle=metal"]}.get(sys.platform)
QUIET = 180  # Seconds without a new picture after which something is wrong. The first one takes longest.
NO_CARD = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]


def main(addon, job, ffmpeg, out):
    job, out = json.loads(Path(job).read_text(encoding="utf-8")), Path(out)
    if "parts" in job:
        total = round(job["timeline"][-1]["end"] * job["rate"])
        cuts = [total * n // job["parts"] for n in range(job["parts"] + 1)]
        job["frames"] = [list(range(a, b)) for a, b in zip(cuts, cuts[1:])]
    elif "stills" in job:
        job["frames"] = [job["stills"]]
    parts = len(job.get("frames", [0]))
    secret, films, trouble, came, finished = secrets.token_hex(12), {}, [], [], threading.Semaphore(0)
    if "parts" in job:
        for n in range(parts):
            films[n] = subprocess.Popen(
                [ffmpeg, "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(job["rate"]), "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264",
                 "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p", "-video_track_timescale", "15360", str(out / f"part{n}.mp4")],
                stdin=subprocess.PIPE)

    class Answer(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body=b"", kind="text/plain", code=200):
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            name = self.path.removeprefix(f"/{secret}/")
            if name == "job":
                self.reply(json.dumps(job).encode(), "application/json")
            elif name in FILES:
                self.reply((STAGE / name).read_bytes(), FILES[name])
            else:
                self.reply(code=404)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            where = urlsplit(self.path)
            name, asked = where.path.removeprefix(f"/{secret}/"), parse_qs(where.query)
            if name == "frame":
                part, number = int(asked["part"][0]), int(asked["n"][0])
                came.append(number)
                if films:
                    films[part].stdin.write(body)
                else:
                    (out / f"{'sheet' if 'sheets' in job else 'still'}-{number}.jpg").write_bytes(body)
            elif name in ("done", "failed"):
                if name == "failed":
                    trouble.append(body.decode("utf-8", "replace"))
                finished.release()
            else:
                return self.reply(code=404)
            self.reply()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    program = next(p for p in Path(addon).glob("chrome-headless-shell*/chrome-headless-shell*") if p.suffix in ("", ".exe"))
    ways = [way for way in (CARD, NO_CARD) if way] if job.get("solid") else [[]]
    for way in ways:
        trouble.clear()
        draw(program, way, parts, f"http://127.0.0.1:{server.server_port}/{secret}/index.html", trouble, finished, came)
        if not trouble:
            break
        if came or way is ways[-1]:
            sys.exit(f"The cartoon could not be drawn: {trouble[0][:600]}")
    for film in films.values():
        film.stdin.close()
        if film.wait():
            sys.exit("The cartoon could not be saved.")


def draw(program, way, parts, page, trouble, finished, came=()):
    """Open the page in as many browsers as there are parts, and wait until all of them are done or one has trouble."""
    browsers = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        try:
            for n in range(parts):
                browsers.append(subprocess.Popen(
                    [str(program), "--no-first-run", "--hide-scrollbars", "--remote-debugging-port=0", "--no-proxy-server", *way, *(["--ignore-gpu-blocklist"] if way else []),
                     f"--user-data-dir={temp}/{n}", *(["--no-sandbox"] if sys.platform == "linux" else []), f"{page}#{n}/{parts}"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            seen, since = len(came), time.monotonic()
            for _ in range(parts):
                while not finished.acquire(timeout=2):
                    if len(came) > seen:
                        seen, since = len(came), time.monotonic()
                    if any(b.poll() is not None for b in browsers):
                        trouble.append("the drawing browser stopped by itself")
                        break
                    if time.monotonic() - since > QUIET:
                        trouble.append("the drawing browser did not draw anything for three minutes")
                        break
                if trouble:
                    break
        finally:
            for browser in browsers:
                browser.kill()
                browser.wait()
    while finished.acquire(blocking=False):  # What the others still said belongs to this try.
        pass


if __name__ == "__main__":
    main(*sys.argv[1:])
