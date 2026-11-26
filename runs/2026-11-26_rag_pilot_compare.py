"""The RAG pilot: each model's score with and without the excerpts of students' summaries, on the same parts.

    uv run python runs/2026-11-26_rag_pilot_compare.py results/rag-pilot

Reads the two reports that runs/2026-11-26_rag_pilot.sh makes in <results>/_reports/: the arm without excerpts
(…~bare+continue) and the arm with them (…~bare+continue+rag-<name>). Both arms answered the same parts at the same
time, so the difference is the excerpts'. A model's score is its share of the points over the parts and runs, an
empty answer counting 0, as in analysis.py; the difference has a 95% paired bootstrap interval over the problems,
which shows how much it depends on which problems are in the sample, not the variation between runs. Prints, per
model, the score of each arm on both exams together and on each, and writes <results>/rag_compare.csv. No exam text.
"""

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import analysis  # noqa: E402
from analysis import Report  # noqa: E402


def paired(before: Report, after: Report, model: str, subset: list, rng: np.random.Generator) -> tuple:
    """The score with excerpts minus the score without, on the same draws of problems: (difference, low, high)."""
    sb, sa = before._by_problem(model, subset, False), after._by_problem(model, subset, False)
    keys = sorted(set(sb) | set(sa))
    gb, tb = (np.array([sb[k][i] if k in sb else 0.0 for k in keys]) for i in (0, 1))
    ga, ta = (np.array([sa[k][i] if k in sa else 0.0 for k in keys]) for i in (0, 1))
    draws = rng.integers(0, len(keys), size=(analysis.DRAWS, len(keys)))
    diff = 100 * (ga[draws].sum(1) / ta[draws].sum(1) - gb[draws].sum(1) / tb[draws].sum(1))
    low, high = np.percentile(diff, [2.5, 97.5])
    return 100 * (ga.sum() / ta.sum() - gb.sum() / tb.sum()), float(low), float(high)


def main() -> None:
    results = Path(sys.argv[1]).resolve()
    reports = sorted((results / "_reports").glob("*~bare+continue*"))
    without = next(r for r in reports if r.name.endswith("~bare+continue"))
    with_rag = next(r for r in reports if "+rag" in r.name)
    before, after = Report(without), Report(with_rag)
    parts = sorted(set(before.parts) & set(after.parts))
    subsets = {"both exams": parts, **{exam.split("_")[0]: [p for p in parts if p[0] == exam]
                                       for exam in sorted({p[0] for p in parts})}}
    rng = np.random.default_rng(analysis.SEED)
    rows = []
    print(f"{with_rag.name.split('~')[1]} against {without.name.split('~')[1]}, {len(parts)} parts\n")
    print(f"{'model':<22}{'parts':<14}{'runs':>5}{'without':>9}{'with':>8}{'difference [95% interval]':>30}")
    for model in sorted(set(before.graded) & set(after.graded)):
        for name, subset in subsets.items():
            sb, sa = before.score(model, subset), after.score(model, subset)
            d = paired(before, after, model, subset, rng)
            rows.append({"model": model, "parts": name, "runs": after.runs, "without": round(sb[0], 1),
                         "with": round(sa[0], 1), "difference": round(d[0], 1), "low": round(d[1], 1),
                         "high": round(d[2], 1)})
            print(f"{model:<22}{name:<14}{after.runs:>5}{sb[0]:>8.1f}%{sa[0]:>7.1f}%"
                  f"{d[0]:>+12.1f} [{d[1]:+.1f}, {d[2]:+.1f}]")
    with (results / "rag_compare.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n-> {results / 'rag_compare.csv'}")


if __name__ == "__main__":
    main()
