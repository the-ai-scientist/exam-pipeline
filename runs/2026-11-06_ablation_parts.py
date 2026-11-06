"""The figure ablation part by part: how DeepSeek V4.1 Flash and Qwen 3.6 35B did on each of the 164 parts with
figures in the question when they saw the figures (baseline v2) and when they did not (runs/2026-11-05_ablation.sh),
graded both times by DeepSeek V4.1 Flash shown the figures.

    uv run python runs/2026-11-06_ablation_parts.py

Per model and run, the score on the 164 parts, of every answer and of the written answers alone. Per part, the mean
share of the points of the four answers (two models, two runs) with the figures and without, and the drop between
them. A part's points also change from one run to the next with the figures seen both times, so the parts are put
into the same groups by the gap between the two runs of v2 (two answers against two), which shows how many parts
the noise alone would put there. Writes <ablation report>/parts_vs_v2.csv and prints a summary; IDs and numbers
only.
"""
import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import short  # noqa: E402
from graders import write  # noqa: E402

GRADER = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash"
MODELS = ("RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash", "RCP-AIaaS/Qwen/Qwen3.6-35B-A3B")
V2 = ROOT / "results/v2/_reports/11-exams"
ABLATION = ROOT / "results/ablation/_reports/10-exams_items-parts"
PARTS = ROOT / "results/ablation/parts.txt"
# groups by the drop in points of 100, without the figures against with them
GROUPS = (("much lower without, 50 or more", 50, None), ("lower without, 20 to 50", 20, 50),
          ("about the same, within 20", -20, 20), ("higher without, 20 or more", None, -20))


def group(drop: float) -> str:
    for name, low, high in GROUPS:
        if (low is None or drop >= low) and (high is None or drop < high):
            return name
    raise ValueError(drop)


def answers(path: Path, parts: set[tuple[str, str]]) -> dict[tuple, dict]:
    """The answers of the two models to the parts, graded by DeepSeek shown the figures, by (model, run, exam,
    item)."""
    found = {}
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["solver_model"], row["run"], row["exam_id"], row["item_id"])
            if (row["grader_model"], row["grader_images"]) == (GRADER, "True") and not row["stale"] \
                    and row["solver_model"] in MODELS and key[2:] in parts:
                found[key] = {"share": float(row["points"]) / float(row["max_points"]),
                              "points": float(row["points"]), "max": float(row["max_points"]),
                              "written": row["answer_chars"] != "0", "answer_type": row["answer_type"],
                              "question figures": int(row["question_figures"])}
    return found


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def score(graded: list[dict]) -> float:
    return 100 * sum(a["points"] for a in graded) / sum(a["max"] for a in graded)


def shares(found: dict[tuple, dict], part: tuple[str, str], runs: tuple[str, ...] = ("1", "2")) -> list[float]:
    return [found[(m, r, *part)]["share"] for m in MODELS for r in runs if (m, r, *part) in found]


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0]).parse_args(argv)
    parts = {tuple(line.strip().split("/", 1)) for line in PARTS.open(encoding="utf-8") if line.strip()}
    seen, unseen = answers(V2 / "items.csv", parts), answers(ABLATION / "items.csv", parts)
    top = {}
    for key, a in {**seen, **unseen}.items():
        top[key[2:]] = a["max"]
    total = sum(top.values())

    print(f"{len(parts)} parts with figures in the question, {total:g} points.\n")
    print(f"{'':22s} {'run':>3s}   {'score, %':>17s}   {'written answers, %':>19s}   {'empty':>11s}")
    print(f"{'':22s} {'':3s}   {'with':>8s} {'without':>8s}   {'with':>9s} {'without':>9s}   {'with':>5s} {'without':>5s}")
    for model in MODELS:
        for run in ("1", "2"):
            line = []
            for found in (seen, unseen):
                mine = [found.get((model, run, *part)) for part in parts]
                graded = [a for a in mine if a]  # as in the report, an answer not graded is left out
                written = [a for a in graded if a["written"]]
                line.append((score(graded), score(written), len(graded) - len(written), len(mine) - len(graded)))
            (s1, w1, e1, m1), (s2, w2, e2, m2) = line
            missing = f"  ({m1} and {m2} not graded)" if m1 or m2 else ""
            print(f"{short(model):22s} {run:>3s}   {s1:8.1f} {s2:8.1f}   {w1:9.1f} {w2:9.1f}   {e1:5d} {e2:5d}{missing}")

    table = []
    for part in sorted(parts):
        with_, without = mean(shares(seen, part)), mean(shares(unseen, part))
        run1, run2 = mean(shares(seen, part, ("1",))), mean(shares(seen, part, ("2",)))
        info = next((found[(m, r, *part)] for found in (seen, unseen) for m in MODELS for r in ("1", "2")
                     if (m, r, *part) in found), {})
        if with_ is None or without is None:
            continue
        drop = 100 * (with_ - without)
        table.append({
            "exam_id": part[0], "item_id": part[1], "answer_type": info.get("answer_type", ""),
            "question figures": info.get("question figures", ""), "max": top[part],
            "with the figures, %": 100 * with_, "without, %": 100 * without, "drop, points": drop,
            "group": group(drop),
            "v2 run 1 against run 2, points": 100 * (run1 - run2) if run1 is not None and run2 is not None else "",
            "empty with": sum(not seen[(m, r, *part)]["written"] for m in MODELS for r in ("1", "2")
                              if (m, r, *part) in seen),
            "empty without": sum(not unseen[(m, r, *part)]["written"] for m in MODELS for r in ("1", "2")
                                 if (m, r, *part) in unseen)})
    write(ABLATION / "parts_vs_v2.csv", table)

    noise = Counter(group(row["v2 run 1 against run 2, points"]) for row in table
                    if row["v2 run 1 against run 2, points"] != "")
    counts = Counter(row["group"] for row in table)
    print("\nParts by the drop without the figures (mean of four answers each), against the gap between the two runs"
          " of v2 with the figures both times (two answers each, so noisier):")
    for name, *_ in GROUPS:
        print(f"  {name:32s} {counts[name]:4d} parts   v2 run 1 against run 2: {noise[name]:4d}")
    drops = [row["drop, points"] for row in table]
    print(f"  mean drop {mean(drops):.1f} points, median {sorted(drops)[len(drops) // 2]:.1f}")

    by_type: dict[str, list[float]] = defaultdict(list)
    for row in table:
        by_type[row["answer_type"]].append(row["drop, points"])
    print("\nMean drop by answer type:")
    for answer_type, values in sorted(by_type.items(), key=lambda kv: -len(kv[1])):
        print(f"  {answer_type:32s} {len(values):4d} parts   {mean(values):6.1f} points")
    print("\nThe ten largest drops:")
    for row in sorted(table, key=lambda row: -row["drop, points"])[:10]:
        print(f"  {row['exam_id']} {row['item_id']} ({row['answer_type']}, {row['max']:g} points): "
              f"{row['with the figures, %']:.0f} -> {row['without, %']:.0f}%")
    print(f"\n-> {ABLATION / 'parts_vs_v2.csv'}")


if __name__ == "__main__":
    main()
