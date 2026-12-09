"""The corrector on top of the RAG run: continue+RAG against continue+RAG+correct, on the same proposals.

    uv run python runs/2026-12-09_rag_correct_compare.py results/rag-full results/rag-correct

The answers of correct+continue+rag-courses (runs/2026-12-08_rag_correct_continue.sh) are built on those of the RAG
run's arm bare+continue+rag-courses: the proposer's requests were replayed from that arm and only the corrector was
asked. Each corrected answer is paired with the answer it corrects (same model, run and part), so their difference is
the corrector's. Three rules keep the pairs to the corrector alone:
- a corrected answer whose text is the proposal's own (the corrector's answer was unusable, so the proposal was
  handed in) keeps the proposal's grade, so that the grader's noise on the same text does not count as an effect;
- a part the corrector could not answer although the proposal exists (the server cut its reply off or refused the
  request: 5 answers in the run of 8 December) counts with the proposal's grade, as if the corrector changed nothing;
- an answer that the grader failed to grade, in either arm, is left out of both.
A run without an answer in either arm scores 0 in both (Apertus, Hydraulik 4.d, run 1), as in analysis.py.

Prints, per model, the score of the continue arm (from the RAG run's report, for the 2x2), of continue+RAG and of
continue+RAG+correct on the pairs, and the corrector's difference with its 95% paired bootstrap interval over the
problems (as runs/2026-11-26_rag_pilot_compare.py), on all exams, on each exam, on each kind of part and by whether
the question shows a figure; then the difference in each run and how many answers the corrector raised, lowered or
left. Writes <after>/correct_compare.csv and <after>/correct_by_run.csv. No exam text.
"""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import analysis
from analysis import Report, short

CONTINUE, RAG, CORRECT = "bare+continue", "bare+continue+rag-courses", "correct+continue+rag-courses"
RUNS = range(1, 6)


def report_folder(results: Path, arm: str) -> Path:
    return next(r for r in (results / "_reports").iterdir() if r.name.endswith(f"~{arm}"))


def read_arm(results: Path, arm: str) -> tuple[dict, set, dict]:
    """(points, answered, text) of one arm, each keyed by (model, run, exam, part): the grade of every graded answer,
    the answers that arrived, and a fingerprint of each answer's text."""
    folder = report_folder(results, arm)
    points, answered, text = {}, set(), {}
    with (folder / "items.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not row["stale"]:
                points[(row["solver_model"], int(row["run"]), row["exam_id"], row["item_id"])] = float(row["points"])
    with (folder / "answers.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            answered.add((row["solver_model"], int(row["run"]), row["exam_id"], row["item_id"]))
    for path in results.glob(f"*/answers/*~{arm}-images/run*/*.json"):
        if not path.name.endswith(".partial.json"):
            a = json.loads(path.read_text(encoding="utf-8"))
            key = (a["model"], a["run"], a["exam_id"], a["item_id"])
            text[key] = hashlib.sha256((a.get("answer") or "").encode("utf-8")).hexdigest()
    return points, answered, text


def pair(before: tuple, after: tuple, models: list[str], parts: list) -> tuple[dict, Counter]:
    """{(model, run, part): (points before, points after)} under the three rules, and how often each rule applied."""
    (bp, ba, bt), (ap, aa, at) = before, after
    pairs, rules = {}, Counter()
    for model in models:
        for run in RUNS:
            for part in parts:
                key = (model, run) + part
                if key not in ba:
                    b = 0.0
                elif key in bp:
                    b = bp[key]
                else:
                    rules["left out: proposal not graded"] += 1
                    continue
                if key in at and at[key] == bt.get(key):
                    a = b
                    rules["proposal handed in: its grade kept"] += 1
                elif key not in aa:
                    a = b
                    if key in ba:
                        rules["no correction: proposal's grade"] += 1
                elif key in ap:
                    a = ap[key]
                else:
                    rules["left out: correction not graded"] += 1
                    continue
                pairs[key] = (b, a)
    return pairs, rules


def scores(pairs: dict, parts_info: dict, model: str, subset: list, rng: np.random.Generator) -> dict:
    """Both arms' scores on the subset and the difference with its 95% paired bootstrap interval over the problems."""
    sums = defaultdict(lambda: np.zeros(3))  # (exam, problem): [before, after, maximum]
    wanted = set(subset)
    for (m, _, *part), (b, a) in pairs.items():
        part = tuple(part)
        if m == model and part in wanted:
            info = parts_info[part]
            sums[(info["exam"], info["problem"])] += (b, a, info["max"])
    table = np.array(list(sums.values()))
    draws = rng.integers(0, len(table), size=(analysis.DRAWS, len(table)))
    drawn = table[draws].sum(axis=1)
    diff = 100 * (drawn[:, 1] - drawn[:, 0]) / drawn[:, 2]
    low, high = np.percentile(diff, [2.5, 97.5])
    b, a, top = table.sum(axis=0)
    return {"rag": 100 * b / top, "rag_correct": 100 * a / top, "difference": 100 * (a - b) / top,
            "low": float(low), "high": float(high)}


def main() -> None:
    rag_results, correct_results = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    continue_report = Report(report_folder(rag_results, CONTINUE))
    rag_report = Report(report_folder(rag_results, RAG))
    parts = sorted(set(rag_report.parts) & set(Report(report_folder(correct_results, CORRECT)).parts))
    before, after = read_arm(rag_results, RAG), read_arm(correct_results, CORRECT)
    models = sorted({key[0] for key in after[1]})
    pairs, rules = pair(before, after, models, parts)
    models.sort(key=lambda m: -scores(pairs, rag_report.parts, m, parts, np.random.default_rng(0))["rag"])

    with (report_folder(rag_results, RAG) / "items.csv").open(encoding="utf-8") as f:
        shown = {(r["exam_id"], r["item_id"]): int(r["question_figures"]) > 0 for r in csv.DictReader(f)}
    types = {p: set(rag_report.parts[p]["types"]) for p in parts}
    subsets = {"all exams": parts}
    subsets |= {exam.split("_")[0]: [p for p in parts if p[0] == exam] for exam in sorted({p[0] for p in parts})}
    subsets |= {"derivation": [p for p in parts if "derivation" in types[p]],
                "explanation or choice": [p for p in parts if types[p] <= {"explanation", "choice"}],
                "drawing": [p for p in parts if "derivation" not in types[p] and not types[p] <= {"explanation",
                                                                                                 "choice"}],
                "figures in the question": [p for p in parts if shown[p]],
                "no figures in the question": [p for p in parts if not shown[p]]}

    rng = np.random.default_rng(analysis.SEED)
    rows = []
    for model in models:
        for name, subset in subsets.items():
            s = scores(pairs, rag_report.parts, model, subset, rng)
            rows.append({"model": short(model), "parts": name, "count": len(subset),
                         "continue": round(continue_report.score(short(model), subset)[0], 1),
                         **{k: round(v, 1) for k, v in s.items()}})

    print(f"{CORRECT} against {CORRECT.replace('correct', 'bare')}, {len(parts)} parts, runs 1-5, paired")
    for rule, n in sorted(rules.items()):
        print(f"  {rule}: {n}")
    print(f"\n{'model':<26}{'parts':<28}{'continue':>9}{'+RAG':>8}{'+correct':>10}{'corrector [95% interval]':>28}")
    for r in rows:
        label = f"{r['parts'][:20]} ({r['count']})"
        print(f"{r['model']:<26}{label:<28}{r['continue']:>8.1f}%{r['rag']:>7.1f}%"
              f"{r['rag_correct']:>9.1f}%{r['difference']:>+13.1f} [{r['low']:+.1f}, {r['high']:+.1f}]")

    by_run = []
    print(f"\n{'model':<26}" + "".join(f"{'run ' + str(r):>9}" for r in RUNS) + "   corrector's difference per run")
    for model in models:
        line = f"{short(model):<26}"
        for run in RUNS:
            sel = [(b, a, rag_report.parts[(k[2], k[3])]["max"]) for k, (b, a) in pairs.items()
                   if k[0] == model and k[1] == run]
            b, a, top = (sum(x[i] for x in sel) for i in range(3))
            by_run.append({"model": short(model), "run": run, "rag": round(100 * b / top, 1),
                           "rag_correct": round(100 * a / top, 1), "difference": round(100 * (a - b) / top, 1)})
            line += f"{100 * (a - b) / top:>+8.1f} "
        print(line)

    print(f"\n{'model':<26}{'raised':>8}{'lowered':>9}{'same grade':>12}   answers the corrector changed in grade")
    for model in models:
        moves = Counter((a > b) - (a < b) for (m, *_), (b, a) in pairs.items() if m == model)
        print(f"{short(model):<26}{moves[1]:>8}{moves[-1]:>9}{moves[0]:>12}")

    for name, table in (("correct_compare.csv", rows), ("correct_by_run.csv", by_run)):
        with (correct_results / name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
        print(f"-> {correct_results / name}")


if __name__ == "__main__":
    main()
