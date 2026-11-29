"""The RAG pilot: each model's score with and without the excerpts of students' summaries, on the same parts.

    uv run python runs/2026-11-26_rag_pilot_compare.py results/rag-pilot

Reads the two reports that runs/2026-11-26_rag_pilot.sh makes in <results>/_reports/: the arm without excerpts
(…~bare+continue) and the arm with them (…~bare+continue+rag-<name>). Both arms answered the same parts at the same
time, so the difference is the excerpts'. A model's score is its share of the points over the parts and runs, an
empty answer counting 0, as in analysis.py; the difference has a 95% paired bootstrap interval over the problems,
which shows how much it depends on which problems are in the sample, not the variation between runs. Prints, per
model, the score of each arm on all exams together, on each exam and on the parts of each answer type (with a
derivation; an explanation or a choice only; the rest, which ask for a drawing), and writes
<results>/rag_compare.csv. The split by answer type was added on 28 November, after the full run's results per exam;
on 29 November, explanations and choices apart, the parts whose question shows a figure or not, and the explanations
and the calculations split by figure.
No exam text.
"""

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import analysis
from analysis import Report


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


def answer_type(report: Report, part: tuple) -> str:
    """The part's answer type in three groups, from its answer types in the question database."""
    types = set(report.parts[part]["types"])
    if "derivation" in types:
        return "derivation"
    return "explanation or choice" if types <= {"explanation", "choice"} else "drawing"


def main() -> None:
    results = Path(sys.argv[1]).resolve()
    reports = sorted((results / "_reports").glob("*~bare+continue*"))
    without = next(r for r in reports if r.name.endswith("~bare+continue"))
    with_rag = next(r for r in reports if "+rag" in r.name)
    before, after = Report(without), Report(with_rag)
    parts = sorted(set(before.parts) & set(after.parts))
    subsets = {"all exams": parts, **{exam.split("_")[0]: [p for p in parts if p[0] == exam]
                                       for exam in sorted({p[0] for p in parts})}}
    kinds = {kind: [p for p in parts if answer_type(before, p) == kind]
             for kind in ("derivation", "explanation or choice", "drawing")}
    # finer groups added on 29 November: explanation and choice apart, and whether the question shows figures (read
    # from the report's items.csv, since Report keeps only the figures of question and solution together)
    with (without / "items.csv").open(encoding="utf-8") as f:
        shown = {(r["exam_id"], r["item_id"]): int(r["question_figures"]) > 0 for r in csv.DictReader(f)}
    groups = {"explanation": [p for p in parts if set(before.parts[p]["types"]) == {"explanation"}],
              "choice": [p for p in parts if set(before.parts[p]["types"]) == {"choice"}],
              "figures in the question": [p for p in parts if shown[p]],
              "no figures in the question": [p for p in parts if not shown[p]]}
    # the two splits overlap (most calculations show figures, most explanations do not), so each kind is also split
    for kind, members in (("explanation", groups["explanation"]), ("derivation", kinds["derivation"])):
        groups[f"{kind}, figures in the question"] = [p for p in members if shown[p]]
        groups[f"{kind}, no figures in the question"] = [p for p in members if not shown[p]]
    models = sorted(set(before.graded) & set(after.graded))

    def row(model: str, name: str, subset: list, rng: np.random.Generator) -> dict:
        sb, sa = before.score(model, subset), after.score(model, subset)
        d = paired(before, after, model, subset, rng)
        return {"model": model, "parts": name, "runs": after.runs, "without": round(sb[0], 1),
                "with": round(sa[0], 1), "difference": round(d[0], 1), "low": round(d[1], 1), "high": round(d[2], 1)}

    rng = np.random.default_rng(analysis.SEED)
    rows = [row(model, name, subset, rng) for model in models for name, subset in subsets.items()]
    # the answer types draw from a generator of their own, so that the rows above stay as they were before them
    rng_kinds = np.random.default_rng(analysis.SEED + 1)
    rows += [row(model, name, subset, rng_kinds) for model in models for name, subset in kinds.items()]
    rng_groups = np.random.default_rng(analysis.SEED + 3)  # likewise; SEED + 2 is the checks script's
    rows += [row(model, name, subset, rng_groups) for model in models for name, subset in groups.items() if subset]
    rows.sort(key=lambda r: models.index(r["model"]))  # stable: each model's exams, then its answer types and groups
    print(f"{with_rag.name.split('~')[1]} against {without.name.split('~')[1]}, {len(parts)} parts\n")
    print(f"{'model':<22}{'parts':<14}{'runs':>5}{'without':>9}{'with':>8}{'difference [95% interval]':>30}")
    for r in rows:
        print(f"{r['model']:<22}{r['parts']:<14}{r['runs']:>5}{r['without']:>8.1f}%{r['with']:>7.1f}%"
              f"{r['difference']:>+12.1f} [{r['low']:+.1f}, {r['high']:+.1f}]")
    with (results / "rag_compare.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n-> {results / 'rag_compare.csv'}")


if __name__ == "__main__":
    main()
