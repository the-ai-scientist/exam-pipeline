"""The corrector on replayed proposals: each corrected answer against the answer it corrects, for the 2x2.

    uv run python runs/2026-12-09_correct_compare.py results/rag-full results/rag-correct
    uv run python runs/2026-12-09_correct_compare.py results/rag-full results/correct-replayed
    uv run python runs/2026-12-09_correct_compare.py results/rag-full results/rag-correct --runs 1,2,3

The second folder holds one corrected arm: correct+continue+rag-courses (runs/2026-12-08_rag_correct_continue.sh, runs
1-5) or correct+continue (runs/2026-12-08_correct_continue_replayed.sh, runs 1-3). Its answers are built on those of
the RAG run's arm of the same name with bare in place of correct: the proposer's requests were replayed from that arm
and only the corrector was asked. Each corrected answer is paired with the answer it corrects (same model, run and
part), so their difference is the corrector's. Three rules keep the pairs to the corrector alone:
- a corrected answer whose text is the proposal's own (the corrector's answer was unusable, so the proposal was
  handed in) keeps the proposal's grade, so that the grader's noise on the same text does not count as an effect;
- a part the corrector could not answer although the proposal exists (the server cut its reply off or refused the
  request) counts with the proposal's grade, as if the corrector changed nothing;
- an answer that the grader failed to grade, in either arm, is left out of both.
A run without an answer in either arm scores 0 in both (Apertus, Hydraulik 4.d, run 1), as in analysis.py.

Prints, per model, the score of the continue arm on the same runs (missing answers 0, ungraded ones left out, as in
analysis.py), of the corrected arm's proposals and of the corrected answers on the pairs, and the corrector's
difference with its 95% paired bootstrap interval over the problems (as runs/2026-11-26_rag_pilot_compare.py), on all
exams, on each exam, on each kind of part and by whether the question shows a figure; then the difference in each run
and how many answers the corrector raised, lowered or left. The interval covers the sampling of problems, not the
variation from run to run. Writes correct_compare.csv and correct_by_run.csv into the second folder (with the runs in
the name when --runs is given). No exam text.
"""

import argparse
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

CONTINUE = "bare+continue"
LABELS = {"bare+continue": "continue", "bare+continue+rag-courses": "+RAG",
          "correct+continue": "+correct", "correct+continue+rag-courses": "+RAG+correct"}


def report_folder(results: Path, arm: str) -> Path:
    return next(r for r in (results / "_reports").iterdir() if r.name.endswith(f"~{arm}"))


def corrected_arm(results: Path) -> str:
    """The name of the one corrected arm reported in the folder."""
    arms = [r.name.split("~", 1)[1] for r in (results / "_reports").iterdir() if "~correct+" in r.name]
    if len(arms) != 1:
        sys.exit(f"expected one corrected arm in {results / '_reports'}, found {arms}")
    return arms[0]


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


def arm_score(arm: tuple, parts_info: dict, model: str, runs: list[int], subset: list) -> float:
    """The arm's score on the subset over the runs, by analysis.py's rules: a missing answer scores 0, an answer the
    grader failed to grade is left out of the maximum."""
    points, answered, _ = arm
    earned = top = 0.0
    for run in runs:
        for part in subset:
            key = (model, run) + part
            if key in answered and key not in points:
                continue
            earned += points.get(key, 0.0)
            top += parts_info[part]["max"]
    return 100 * earned / top


def pair(before: tuple, after: tuple, models: list[str], runs: list[int], parts: list) -> tuple[dict, Counter]:
    """{(model, run, exam, part): (points before, points after)} under the three rules, and how often each rule
    applied."""
    (bp, ba, bt), (ap, aa, at) = before, after
    pairs, rules = {}, Counter()
    for model in models:
        for run in runs:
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
    return {"before": 100 * b / top, "after": 100 * a / top, "difference": 100 * (a - b) / top,
            "low": float(low), "high": float(high)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("proposals", type=Path, help="the RAG run's results folder, which holds the proposals")
    parser.add_argument("corrected", type=Path, help="the results folder of the corrected arm")
    parser.add_argument("--runs", help="runs to compare, e.g. 1,2,3 (default: all runs of the corrected arm)")
    args = parser.parse_args()
    rag_results, correct_results = args.proposals.resolve(), args.corrected.resolve()

    after_arm = corrected_arm(correct_results)
    before_arm = after_arm.replace("correct", "bare", 1)
    before_label, after_label = LABELS[before_arm], LABELS[after_arm]
    before_report = Report(report_folder(rag_results, before_arm))
    parts = sorted(set(before_report.parts) & set(Report(report_folder(correct_results, after_arm)).parts))
    before, after = read_arm(rag_results, before_arm), read_arm(correct_results, after_arm)
    continued = read_arm(rag_results, CONTINUE) if before_arm != CONTINUE else None
    runs = sorted({key[1] for key in after[1]})
    if args.runs:
        runs = [int(r) for r in args.runs.split(",")]
    models = sorted({key[0] for key in after[1]})
    pairs, rules = pair(before, after, models, runs, parts)
    info = before_report.parts
    models.sort(key=lambda m: -scores(pairs, info, m, parts, np.random.default_rng(0))["before"])

    with (report_folder(rag_results, before_arm) / "items.csv").open(encoding="utf-8") as f:
        shown = {(r["exam_id"], r["item_id"]): int(r["question_figures"]) > 0 for r in csv.DictReader(f)}
    types = {p: set(info[p]["types"]) for p in parts}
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
            s = scores(pairs, info, model, subset, rng)
            row = {"model": short(model), "parts": name, "count": len(subset)}
            if continued:
                row["continue"] = round(arm_score(continued, info, model, runs, subset), 1)
            row |= {before_label: round(s["before"], 1), after_label: round(s["after"], 1),
                    "corrector": round(s["difference"], 1), "low": round(s["low"], 1), "high": round(s["high"], 1)}
            rows.append(row)

    print(f"{after_arm} against {before_arm}, {len(parts)} parts, runs {','.join(map(str, runs))}, paired")
    for rule, n in sorted(rules.items()):
        print(f"  {rule}: {n}")
    columns = (["continue"] if continued else []) + [before_label, after_label]
    print(f"\n{'model':<26}{'parts':<28}" + "".join(f"{c:>13}" for c in columns) + f"{'corrector [95% interval]':>28}")
    for r in rows:
        label = f"{r['parts'][:20]} ({r['count']})"
        print(f"{r['model']:<26}{label:<28}" + "".join(f"{r[c]:>12.1f}%" for c in columns)
              + f"{r['corrector']:>+13.1f} [{r['low']:+.1f}, {r['high']:+.1f}]")

    by_run = []
    print(f"\n{'model':<26}" + "".join(f"{'run ' + str(r):>9}" for r in runs) + "   corrector's difference per run")
    for model in models:
        line = f"{short(model):<26}"
        for run in runs:
            sel = [(b, a, info[(k[2], k[3])]["max"]) for k, (b, a) in pairs.items() if k[0] == model and k[1] == run]
            b, a, top = (sum(x[i] for x in sel) for i in range(3))
            by_run.append({"model": short(model), "run": run, before_label: round(100 * b / top, 1),
                           after_label: round(100 * a / top, 1), "corrector": round(100 * (a - b) / top, 1)})
            line += f"{100 * (a - b) / top:>+8.1f} "
        print(line)

    print(f"\n{'model':<26}{'raised':>8}{'lowered':>9}{'same grade':>12}   answers the corrector changed in grade")
    for model in models:
        moves = Counter((a > b) - (a < b) for (m, *_), (b, a) in pairs.items() if m == model)
        print(f"{short(model):<26}{moves[1]:>8}{moves[-1]:>9}{moves[0]:>12}")

    suffix = f"_runs{'-'.join(map(str, runs))}" if args.runs else ""
    for name, table in ((f"correct_compare{suffix}.csv", rows), (f"correct_by_run{suffix}.csv", by_run)):
        with (correct_results / name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
        print(f"-> {correct_results / name}")


if __name__ == "__main__":
    main()
