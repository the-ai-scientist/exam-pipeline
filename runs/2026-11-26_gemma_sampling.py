"""Gemma 4 31B's garbled answers and the sampling pilot.

    uv run python runs/2026-11-26_gemma_sampling.py check     # how often each model garbles, in the saved answers
    uv run python runs/2026-11-26_gemma_sampling.py select    # the pilot's parts
    uv run python runs/2026-11-26_gemma_sampling.py compare   # the pilot's settings, once it has run and is graded

Gemma's answers sometimes degenerate: a phrase repeated until the limit, letters of other scripts, or broken tokens
such as "asHSP}". An answer counts as garbled when Théo's detector finds a repetition at its end
(harnesses.agent.repetition_start), when more than 0.5% of its letters belong to scripts other than Latin and Greek
(Greek letters are normal in mathematics), or when it has more than 5 tokens per 1,000 words in which a lowercase letter
runs into capitals. In v1, v2 and the run of 14 November this held for 10.5% of Gemma's answers and 0.1% of Apertus
70B's, which runs on the same CSCS server, and mostly for answers that ran on until the time or token limit. The
answers were sent without sampling settings, so the server's defaults applied. The pilot
(runs/2026-11-26_gemma_sampling_pilot.sh, which needs solve --top-p and --top-k and is kept with them on the branch
sampling-settings, commit 7e10331, not merged into main) answered the same parts with Google's recommended settings for Gemma
and with a low temperature, next to the server's defaults, at the same time, on 26 November 2026. None of them made
the garbling rarer (33, 39 and 34 of 120 answers garbled with the defaults, Google's settings and temperature 0.3), so
its cause is more likely the deployment on CSCS than the sampling, and Gemma keeps the server's defaults.

check writes results/gemma-check/indicators.csv and, for Leo to read, results/gemma-check/review.md with the start and
end of each garbled answer of Gemma; it prints counts only. select writes results/gemma-sampling-pilot/parts.txt: 40
parts on which Gemma garbled at least once and 20 on which it never did, drawn with seed 26 from the ten exams of v3.
compare prints, per setting, the share of garbled answers, how the answers ended and their score, on both groups of
parts. No exam text is printed.
"""

import csv
import json
import random
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import strip_thinking
from harnesses.agent import repetition_start

GEMMA = "gemma-4-31B-it"
CHECK = ROOT / "results" / "gemma-check"
PILOT = ROOT / "results" / "gemma-sampling-pilot"
SETTINGS = ("default", "google", "t03")  # the folders of the pilot script, one per setting
SAVED = {"v1": "results/v1", "v2": "results/v2", "h1-rerun": "results/harness-1/rerun"}
LEFT_OUT = "physik-bauing"  # not in v3's ten exams
FOREIGN = ("CJK", "CYRILLIC", "ARABIC", "HANGUL", "HIRAGANA", "KATAKANA", "DEVANAGARI", "THAI", "HEBREW", "TAMIL",
           "BENGALI", "ARMENIAN", "GEORGIAN", "ETHIOPIC")
GLUED = re.compile(r"[a-z][A-Z]{2,}")


def kinds(text: str) -> list[str]:
    """How an answer's text is garbled: an empty list for a coherent one."""
    letters = [c for c in text if c.isalpha()]
    foreign = sum(any(script in unicodedata.name(c, "") for script in FOREIGN) for c in letters)
    found = []
    if text and repetition_start(text) is not None:
        found.append("loop")
    if letters and foreign / len(letters) > 0.005:
        found.append("foreign script")
    if 1000 * len(GLUED.findall(text)) / max(1, len(text.split())) > 5:
        found.append("glued tokens")
    return found


def answers(root: Path, model: str):
    """(path, answer, text) of every answer of the model in a results folder."""
    for path in sorted(root.glob(f"*/answers/*{model}*/run*/*.json")):
        if not path.name.endswith(".partial.json"):
            a = json.loads(path.read_text(encoding="utf-8"))
            yield path, a, strip_thinking(a.get("answer") or "")


def score(path: Path) -> float | None:
    """The answer's share of the points under the grader shown the figures, or None without a grade."""
    exam = path.parents[3]
    for grade in exam.glob(f"grades/*-images/{path.parts[-3]}/{path.parts[-2]}/{path.name}"):
        g = json.loads(grade.read_text(encoding="utf-8"))
        return g["points"] / g["max_points"] if g["max_points"] else None
    return None


def check() -> None:
    rows = []
    for dataset, folder in SAVED.items():
        for model in (GEMMA, "Apertus-v1.5-70B", "Qwen3.6-35B-A3B"):
            for path, a, text in answers(ROOT / folder, model):
                rows.append({"dataset": dataset, "model": model, "run": a["run"], "exam_id": a["exam_id"],
                             "item_id": a["item_id"], "created": a.get("created", ""), "finish": a["finish_reason"],
                             "chars": len(text), "garbled": "+".join(kinds(text)), "score": score(path),
                             "path": str(path.relative_to(ROOT))})
    CHECK.mkdir(parents=True, exist_ok=True)
    with (CHECK / "indicators.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{'dataset':<10}{'model':<20}{'run':>4}{'answers':>9}{'garbled':>9}")
    groups = defaultdict(list)
    for r in rows:
        groups[r["dataset"], r["model"], r["run"]].append(r)
    for (dataset, model, run), rs in sorted(groups.items()):
        print(f"{dataset:<10}{model:<20}{run:>4}{len(rs):>9}{sum(bool(r['garbled']) for r in rs):>9}")
    with (CHECK / "review.md").open("w", encoding="utf-8") as f:
        f.write("# Gemma's garbled answers (local only: contains model output)\n\n")
        for r in rows:
            if r["model"] == GEMMA and r["garbled"]:
                text = strip_thinking(json.loads((ROOT / r["path"]).read_text(encoding="utf-8")).get("answer") or "")
                f.write(f"## {r['dataset']} run {r['run']} {r['exam_id']} {r['item_id']} ({r['garbled']}; finish "
                        f"{r['finish']})\n\n```\n{text[:600].replace('```', "'''")}\n[...]\n"
                        f"{text[-300:].replace('```', "'''")}\n```\n\n")
    print(f"-> {CHECK}/indicators.csv, review.md")


def select() -> None:
    rows = list(csv.DictReader((CHECK / "indicators.csv").open(encoding="utf-8")))
    gemma = [r for r in rows if r["model"] == GEMMA and not r["exam_id"].startswith(LEFT_OUT)]
    parts = sorted({(r["exam_id"], r["item_id"]) for r in gemma})
    garbled = sorted({(r["exam_id"], r["item_id"]) for r in gemma if r["garbled"]})
    clean = [p for p in parts if p not in set(garbled)]
    rng = random.Random(26)
    chosen = {"garbled before": rng.sample(garbled, min(40, len(garbled))), "never garbled": rng.sample(clean, 20)}
    PILOT.mkdir(parents=True, exist_ok=True)
    with (PILOT / "parts.txt").open("w", encoding="utf-8") as f:
        for group, picked in chosen.items():
            f.write(f"# {group}\n" + "".join(f"{exam}/{item}\n" for exam, item in sorted(picked)))
    print(f"{len(garbled)} parts with a garbled answer of Gemma, {len(clean)} without; chose "
          f"{len(chosen['garbled before'])} and {len(chosen['never garbled'])} -> {PILOT / 'parts.txt'}")


def compare(folder: Path = PILOT) -> None:
    """The settings of the pilot in this folder (the fake dry run has its own), on the parts of PILOT/parts.txt."""
    group, current = {}, None
    for line in (PILOT / "parts.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            current = line[2:]
        elif line.strip():
            group[tuple(line.strip().split("/", 1))] = current
    print(f"{'setting':<9}{'parts':<16}{'answers':>8}{'garbled':>9}{'ended':>7}{'cut at time':>13}{'score':>8}")
    for setting in SETTINGS:
        rows = defaultdict(list)
        for path, a, text in answers(folder / setting, GEMMA):
            rows[group.get((a["exam_id"], a["item_id"]), "?")].append((a, text, score(path)))
        for name in ("garbled before", "never garbled"):
            rs = rows.get(name, [])
            if not rs:
                continue
            scores = [s for _, _, s in rs if s is not None]
            print(f"{setting:<9}{name:<16}{len(rs):>8}{sum(bool(kinds(t)) for _, t, _ in rs):>9}"
                  f"{sum(a['finish_reason'] == 'stop' for a, _, _ in rs):>7}"
                  f"{sum(a['finish_reason'] == 'time' for a, _, _ in rs):>13}"
                  + (f"{100 * sum(scores) / len(scores):>7.1f}%" if scores else f"{'-':>8}"))


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "check"
    if step == "compare" and len(sys.argv) > 2:
        compare(ROOT / sys.argv[2])
    else:
        {"check": check, "select": select, "compare": compare}[step]()
