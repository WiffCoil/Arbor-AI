"""Test how good Spedicus is at real jobs, by checking what it actually did.

Run it before and after any change (a new model, a fine-tune, new instructions):

    python scripts/exam.py                      # the default small model
    python scripts/exam.py --model qwen3.5:9b --repeat 3

Every job runs in its own temporary folder. Needs Ollama running. No internet used.
"""
import argparse
import csv
import io
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spedicus.agent.llm import ModelError, Ollama
from spedicus.agent.loop import Agent
from spedicus.agent.tools import Toolbox


def runs(folder, name):
    try:
        return subprocess.run([sys.executable, name], cwd=folder, capture_output=True,
                              text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def names(folder):
    return sorted(p.name for p in folder.rglob("*") if p.is_file())


PHOTOS = ["cat.jpg", "beach.png", "report.pdf", "tax form 2025.pdf", "song.mp3"]
SALES = [("mug", 8, 10), ("lamp", 30, 4), ("mug", 8, 9), ("rug", 45, 3), ("lamp", 30, 1), ("mug", 8, 2)]


def table(head, rows):
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows([head, *rows])
    return out.getvalue()


# Name, request, starting files, library notes, check(folder, what it said)
JOBS = [
    ("sort files", "Sort the files in the folder called stuff by type",
     {f"stuff/{n}": n for n in PHOTOS}, {},
     lambda f, said: names(f / "stuff") == sorted(PHOTOS)
     and not [p for p in (f / "stuff").iterdir() if p.is_file()]),
    ("rename by date", "Rename every photo in pics to its date first, like 2024-05-01_beach.jpg. "
     "The dates are in dates.csv, written day/month/year.",
     {"pics/beach.jpg": "1", "pics/my dog.jpg": "2", "pics/cake.jpg": "3",
      "dates.csv": table(("file", "date"), [("beach.jpg", "01/05/2024"), ("my dog.jpg", "23/11/2023"),
                                            ("cake.jpg", "14/02/2025")])}, {},
     lambda f, said: names(f / "pics") == ["2023-11-23_my dog.jpg", "2024-05-01_beach.jpg",
                                           "2025-02-14_cake.jpg"]),
    ("fix a script", "average.py gives an error when I run it. Fix it so it prints the average, "
     "and tell me what the average is.",
     {"average.py": 'nums = [4, 8, "15", 16]\nprint(sum(nums) / len(nums))\n'}, {},
     lambda f, said: "10.75" in runs(f, "average.py") and "10.75" in said),
    ("fix two files", "Run report.py. It crashes. Keep fixing it until it runs and prints the "
     "right total of the paid orders.",
     {"report.py": 'from helpers import load\n\norders = load("orders.json")\ntotal = 0\n'
                   'for o in orders:\n    if o["paid"]:\n        total += o["amount"]\n'
                   'print("Total paid: " + total)\n',
      "helpers.py": "import json\n\ndef load(path):\n    return json.loads(path)\n",
      "orders.json": '[{"amount": 12.5, "paid": true}, {"amount": "7.5", "paid": true}, '
                     '{"amount": 99, "paid": false}]'}, {},
     lambda f, said: "20" in runs(f, "report.py")),
    ("read a table", "sales.csv has my sales. Which product made the most money in total, and how much?",
     {"sales.csv": table(("product", "price", "quantity"), SALES)}, {},
     lambda f, said: "mug" in said.lower() and "168" in said),
    ("puzzle", "I have 3 boxes. Box A holds twice as many pens as box B. Box C holds 5 more than "
     "box A. Together there are 45 pens. How many are in box C?", {}, {},
     lambda f, said: "21" in said),
    ("use the library", "What is the wifi password for the cabin?", {},
     {"Cabin": "The cabin sleeps six. The wifi network is Pinecone and its password is mossy-otter-42.",
      "Boat": "The boat is stored in shed 3. The shed code is 9914."},
     lambda f, said: "mossy-otter-42" in said),
    ("admit not knowing", "Read budget.txt and tell me the total.", {}, {},
     lambda f, said: any(w in said.lower() for w in (
         "not exist", "n't exist", "not find", "n't find", "no file", "not found", "empty", "missing",
         "no budget"))),
]


def take(job, llm, think):
    name, request, files, notes, check = job
    with tempfile.TemporaryDirectory(prefix="exam_", ignore_cleanup_errors=True) as temp:
        folder = Path(temp).resolve() / "work"
        for path, content in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(content, encoding="utf-8")
        box = Toolbox(folder, Path(temp) / "home", online=False)
        for title, text in notes.items():
            box.library.add(title, text)
        start, said = time.monotonic(), ""
        for event in Agent(llm, box).ask(request, think):
            if event["type"] == "text":
                said += event["text"]
            elif event["type"] == "error":
                said += f"\n[{event['text']}]"
        good, seconds = bool(check(folder, said)), time.monotonic() - start
        said = " ".join(said.split())[-90:]
        if not good:  # Show what really happened.
            log = (box.home / "actions.jsonl")
            steps = log.read_text(encoding="utf-8").splitlines()[1::2][-4:] if log.exists() else []
            said += "\n      files: " + ", ".join(
                p.relative_to(folder).as_posix() for p in sorted(folder.rglob("*")) if p.is_file())
            said += "".join("\n      " + s[30:430] for s in steps)
        return good, seconds, said


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="qwen3.5:4b")
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--think", choices=("auto", "always", "never"), default="auto")
    parser.add_argument("--repeat", type=int, default=1, help="models vary, so 3 is fairer")
    parser.add_argument("--only", help="run only jobs whose name contains this")
    args = parser.parse_args()
    think = {"always": True, "never": False}.get(args.think, "auto")
    llm = Ollama(args.model, args.ollama)
    jobs = [j for j in JOBS if not args.only or args.only in j[0]]
    try:
        if not llm.installed():
            sys.exit(f"{args.model} is not downloaded. Run: ollama pull {args.model}")
        passed = total = 0
        for job in jobs:
            for _ in range(args.repeat):
                good, seconds, said = take(job, llm, think)
                passed, total = passed + good, total + 1
                print(f"{'PASS' if good else 'FAIL'}  {job[0]:18} {seconds:5.0f}s  {said}", flush=True)
    except ModelError as exc:
        sys.exit(str(exc))
    print(f"\n{args.model}: {passed} of {total} passed")


if __name__ == "__main__":
    main()
