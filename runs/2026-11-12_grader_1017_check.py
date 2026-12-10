"""Does DeepSeek V4.1 Flash 1017 grade like DeepSeek V4.1 Flash, the grader of baseline v2?

On the evening of 11 Nov 2026 the server stopped listing RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash and began listing
RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017; whether it is the same model under a new name or a new checkpoint is
not stated. This script lets the new name grade, shown the figures, 60 answers of v2 that the old one graded the same
way, and compares the points. Graded twice with the same request, the old DeepSeek gave the same points to 93-94% of
the answers (docs/results/graders.md), so a model that is the same should come close to that on the parts without figures,
without moving the points in one direction.

    uv run python runs/2026-11-12_grader_1017_check.py draw
    uv run python pipeline.py --results results/harness-1/grader-check grade problemdb/data --allow-draft --images \\
        --model RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017 --items results/harness-1/grader-check/parts.txt \\
        --parallel 16 --rate 13
    uv run python runs/2026-11-12_grader_1017_check.py compare

draw copies the answers (30 on parts without figures, 30 on parts with figures in the question or the solution, drawn
with seed 12 among the written answers of v2 whose grade is not stale) into results/harness-1/grader-check/, laid out as in
results/v2, and writes parts.txt. compare writes compare.csv and prints the agreement; IDs and numbers only.
"""
import csv
import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import model_folder, slug  # noqa: E402

OLD = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash"
NEW = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017"
V2 = ROOT / "results/v2"
OUT = ROOT / "results/harness-1/grader-check"
PER_GROUP = 30
SAME_TWICE = "93-94%"  # the old DeepSeek's own agreement with itself, docs/results/graders.md


def sample() -> list[dict]:
    with (V2 / "_reports/11-exams/items.csv").open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if (r["grader_model"], r["grader_images"], r["stale"]) == (OLD, "True", "")
                and r["answer_chars"] not in ("", "0")]
    rng = random.Random(12)
    plain = sorted((r for r in rows if r["figures"] == "0"), key=lambda r: tuple(r.values()))
    figures = sorted((r for r in rows if r["figures"] != "0"), key=lambda r: tuple(r.values()))
    return rng.sample(plain, PER_GROUP) + rng.sample(figures, PER_GROUP)


def answer_path(root: Path, row: dict) -> Path:
    return (root / row["exam_id"] / "answers" / model_folder(row["solver_model"], row["solver_images"] == "True")
            / f"run{row['run']}" / f"{slug(row['item_id'])}.json")


def grade_path(root: Path, grader: str, row: dict) -> Path:
    return (root / row["exam_id"] / "grades" / model_folder(grader, True)
            / model_folder(row["solver_model"], row["solver_images"] == "True") / f"run{row['run']}"
            / f"{slug(row['item_id'])}.json")


def draw() -> None:
    rows = sample()
    for row in rows:
        target = answer_path(OUT, row)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(answer_path(V2, row), target)
    parts = sorted({f"{r['exam_id']}/{r['item_id']}" for r in rows})
    (OUT / "parts.txt").write_text("".join(f"{p}\n" for p in parts), encoding="utf-8")
    (OUT / "sample.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"{len(rows)} answers to {len(parts)} parts copied to {OUT}")


def compare() -> None:
    rows = json.loads((OUT / "sample.json").read_text(encoding="utf-8"))
    out = []
    for row in rows:
        old = json.loads(grade_path(V2, OLD, row).read_text(encoding="utf-8"))
        path = grade_path(OUT, NEW, row)
        if not path.exists():
            continue
        new = json.loads(path.read_text(encoding="utf-8"))
        out.append({"exam_id": row["exam_id"], "item_id": row["item_id"], "solver": row["solver_model"],
                    "run": row["run"], "figures": "no figures" if row["figures"] == "0" else "figures",
                    "old": old["points"], "new": new["points"], "max": old["max_points"],
                    "diff_percent": round(100 * (new["points"] - old["points"]) / old["max_points"], 1)})
    if not out:
        sys.exit("No grades by the new name yet.")
    with (OUT / "compare.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(out[0]))
        writer.writeheader()
        writer.writerows(out)
    print(f"Graded by {NEW} against {OLD}, both shown the figures (old grader with itself: {SAME_TWICE} same)")
    for name in ("no figures", "figures", "all"):
        group = [r for r in out if name in ("all", r["figures"])]
        same = sum(r["old"] == r["new"] for r in group)
        diffs = [r["diff_percent"] for r in group]
        print(f"  {name:<11} {len(group):>3} answers: same points {same}/{len(group)} ({100 * same / len(group):.0f}%), "
              f"mean difference {sum(diffs) / len(diffs):+.1f}% of the part, "
              f"mean absolute {sum(map(abs, diffs)) / len(diffs):.1f}%, "
              f"higher {sum(d > 0 for d in diffs)}, lower {sum(d < 0 for d in diffs)}")
    print(f"-> {OUT / 'compare.csv'}")


if __name__ == "__main__":
    {"draw": draw, "compare": compare}[sys.argv[1] if len(sys.argv) > 1 else ""]()
