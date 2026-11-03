#!/usr/bin/env python3
"""How far the graders agree, when several graded the same answers: the comparison from which the grader of the
benchmark is chosen, and the answers that are graded by hand.

    uv run python graders.py results/v2/_reports/11-exams
    uv run python graders.py results/v2/_reports/11-exams --retest results/v2_retest/_reports/11-exams

Reads the report's items.csv (one row per grade) and writes into <report>/graders/:

    agreement.csv      each pair of graders on the answers both graded: how many points apart they are, which one is
                       stricter, how often they give the same points
    alpha.csv          Krippendorff's alpha of the graders together, overall and per kind of part and of answer
    images.csv         each grader that also graded with the figures: with minus without, on the same answers
    leaderboard.csv    the score of every model as each grader sees it
    bias.csv           how much more a grader gives each model than the median of the graders of other families, and
                       whether it favours the answers of its own family
    costs.csv          seconds, tokens and attempts per grade, and the answers a grader could not grade
    disagreements.csv  every answer with the points of each grader, the most disputed first

A grader is a model together with whether it was shown the figures ("Kimi K2.7 with figures"). With --retest, the
grades in another report of the same answers count as a second grading by the same graders, which shows how much a
grader's points vary on their own. Empty answers are left out of every comparison except the leaderboard: they get 0
without a request, so they would make the graders look closer than they are. Grades are compared as shares of the
part's maximum, and intervals come from a bootstrap over the problems, as in analysis.py, since the parts of a
problem share their introduction.
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from collections.abc import Callable
from itertools import combinations
from pathlib import Path

import numpy as np

from analysis import DRAWS, SEED, label, short

KINDS = ("no figures", "question figures", "solution figures")
TYPES = (("calculation", "derivation"), ("written explanation", "explanation"), ("multiple choice", "choice"),
         ("drawing", "drawing"))
FAMILIES = ("deepseek", "qwen", "glm", "kimi", "gpt-oss", "nemotron", "gemma", "apertus")
RETEST = ", second grading"
FIGURES = " with figures"


def kind(row: dict) -> str:
    """Where a part has figures; a report from before November 2026 counts the solution's figures with the question's."""
    if row.get("solution_figures", "") == "":
        return "question figures" if int(row["figures"]) else "no figures"
    if int(row["solution_figures"]):
        return "solution figures"
    return "question figures" if int(row["question_figures"]) else "no figures"


def family(name: str) -> str:
    """The family of a model or grader by its name, so that a grader is not compared with its own kind."""
    lower = name.lower()
    return next((f for f in FAMILIES if f in lower), lower)


class Grades:
    """The grades of a report, and of a second grading of its answers, per grader and answer."""

    def __init__(self, report: Path, retest: Path | None = None) -> None:
        self.points: dict[str, dict[tuple, float]] = defaultdict(dict)  # grader: {answer: points}
        self.costs: dict[str, list[dict]] = defaultdict(list)
        self.answers: dict[tuple, dict] = {}  # answer: what is known about it and its part
        self._read(report, "")
        if retest:
            self._read(retest, RETEST)
        # text graders first, then those shown the figures, then the second gradings
        self.graders = sorted(self.points, key=lambda g: (RETEST in g, FIGURES in g, g))

    def _read(self, folder: Path, suffix: str) -> None:
        with (folder / "items.csv").open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["stale"]:
                    continue
                grader = label(row["grader_model"], row["grader_images"]) + suffix
                answer = (row["solver_model"], row["solver_images"], row["run"], row["exam_id"], row["item_id"])
                self.points[grader][answer] = float(row["points"])
                self.answers.setdefault(answer, {
                    "model": short(row["solver_model"]), "run": row["run"], "exam_id": row["exam_id"],
                    "item_id": row["item_id"], "problem": (row["exam_id"], row.get("problem") or row["item_id"]),
                    "max": float(row["max_points"]), "kind": kind(row), "types": row["answer_type"].split("+"),
                    "written": row["answer_chars"] != "0"})
                self.costs[grader].append({key: row.get(f"grade_{key}", "") for key in ("attempts", "seconds",
                                                                                         "tokens")})

    def share(self, grader: str, answer: tuple) -> float:
        return self.points[grader][answer] / self.answers[answer]["max"]

    def shared(self, graders: list[str], kinds: tuple = KINDS, written: bool = True) -> list[tuple]:
        """The answers that every one of the graders graded, on the parts of the given kinds."""
        first, *rest = graders
        return [a for a in self.points[first] if all(a in self.points[g] for g in rest)
                and self.answers[a]["kind"] in kinds and (self.answers[a]["written"] or not written)]

    def problems(self, answers: list[tuple]) -> list[tuple]:
        return [self.answers[a]["problem"] for a in answers]


# --- statistics ---------------------------------------------------------------------------------------------------


def draws(clusters: list, rng: np.random.Generator) -> tuple[np.ndarray, int, np.ndarray]:
    """The index of each value's cluster, the number of clusters, and DRAWS draws of the clusters with replacement."""
    ids = {c: i for i, c in enumerate(dict.fromkeys(clusters))}
    index = np.array([ids[c] for c in clusters], dtype=int)
    return index, len(ids), rng.integers(0, len(ids), size=(DRAWS, len(ids)))


def ratio(numerator: np.ndarray, denominator: np.ndarray, clusters: list,
          rng: np.random.Generator) -> tuple[float, float, float]:
    """Sum of the numerators over sum of the denominators, with a 95% interval over the clusters; a mean when the
    denominators are all 1."""
    index, n, drawn = draws(clusters, rng)
    num = np.bincount(index, weights=numerator, minlength=n)[drawn].sum(1)
    den = np.bincount(index, weights=denominator, minlength=n)[drawn].sum(1)
    low, high = np.nanpercentile(num / np.where(den > 0, den, np.nan), [2.5, 97.5])
    return float(numerator.sum() / denominator.sum()), float(low), float(high)


def mean(values: np.ndarray, clusters: list, rng: np.random.Generator) -> tuple[float, float, float]:
    return ratio(values, np.ones_like(values), clusters, rng)


def alpha_sums(units: list[np.ndarray]) -> np.ndarray:
    """Per unit with at least two values: their number, sum and sum of squares, and their disagreement, the sum of
    (a - b)² over the ordered pairs within the unit divided by one less than the number of values."""
    rows = []
    for values in units:
        m = len(values)
        if m >= 2:
            s1, s2 = values.sum(), (values ** 2).sum()
            rows.append((m, s1, s2, 2 * (m * s2 - s1 ** 2) / (m - 1)))
    return np.array(rows, dtype=float).reshape(-1, 4)


def alpha_from(sums: np.ndarray) -> np.ndarray:
    """Krippendorff's alpha for interval data from summed unit rows (the last axis): 1 minus the observed
    disagreement within the units over the disagreement expected between any two values (Krippendorff 2011,
    "Computing Krippendorff's alpha-reliability")."""
    n, s1, s2, within = (sums[..., i] for i in range(4))
    expected = 2 * (n * s2 - s1 ** 2)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(expected > 0, 1 - (n - 1) * within / expected, np.nan)


def krippendorff(units: list[list[float]]) -> float:
    """Krippendorff's alpha for interval data; each unit lists the values it got, missing ones left out."""
    return float(alpha_from(alpha_sums([np.asarray(u, dtype=float) for u in units]).sum(0)))


def alpha(units: list[np.ndarray], clusters: list, rng: np.random.Generator) -> tuple[float, float, float, int]:
    """(alpha, low, high, units): alpha with a 95% interval over the clusters of the units."""
    keep = [i for i, values in enumerate(units) if len(values) >= 2]
    if not keep:
        return float("nan"), float("nan"), float("nan"), 0
    sums = alpha_sums([units[i] for i in keep])
    index, n, drawn = draws([clusters[i] for i in keep], rng)
    per_cluster = np.stack([np.bincount(index, weights=sums[:, j], minlength=n) for j in range(4)], axis=1)
    drawn_alpha = alpha_from(per_cluster[drawn].sum(1))
    low, high = percentile(drawn_alpha, 2.5), percentile(drawn_alpha, 97.5)  # nan when all values are equal
    return float(alpha_from(sums.sum(0))), low, high, len(keep)


def pearson(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


# --- tables -------------------------------------------------------------------------------------------------------


def agreement(g: Grades) -> list[dict]:
    rows = []
    for a, b in combinations(g.graders, 2):
        for name, kinds in [("all", KINDS)] + [(k, (k,)) for k in KINDS]:
            answers = g.shared([a, b], kinds)
            if not answers:
                continue
            pa = np.array([g.points[a][x] for x in answers])
            pb = np.array([g.points[b][x] for x in answers])
            sa = np.array([g.share(a, x) for x in answers])
            sb = np.array([g.share(b, x) for x in answers])
            rows.append({"grader A": a, "grader B": b, "parts": name, "answers": len(answers),
                         "mean difference, points": np.abs(pa - pb).mean(),
                         "mean difference, % of the part": 100 * np.abs(sa - sb).mean(),
                         "A minus B, % of the part": 100 * (sa - sb).mean(),
                         "same points, %": 100 * (pa == pb).mean(), "correlation": pearson(sa, sb)})
    return rows


def subsets(g: Grades) -> list[tuple[str, Callable[[tuple], bool]]]:
    by_kind = [(k, lambda a, k=k: g.answers[a]["kind"] == k) for k in KINDS]
    by_type = [(title, lambda a, t=t: t in g.answers[a]["types"]) for title, t in TYPES]
    return [("all", lambda a: True)] + by_kind + by_type


def alpha_table(g: Grades, rng: np.random.Generator) -> list[dict]:
    groups = [("text graders", [x for x in g.graders if FIGURES not in x and RETEST not in x]),
              ("graders shown the figures", [x for x in g.graders if FIGURES in x and RETEST not in x])]
    written = [a for a in g.answers if g.answers[a]["written"]]
    rows = []
    for group, graders in groups:
        if len(graders) < 2:
            continue
        for name, keep in subsets(g):
            answers = [a for a in written if keep(a)]
            units = [np.array([g.share(x, a) for x in graders if a in g.points[x]]) for a in answers]
            value, low, high, count = alpha(units, g.problems(answers), rng)
            if count:
                rows.append({"graders": group, "parts": name, "alpha": value, "low": low, "high": high,
                             "answers": count, "who": ", ".join(graders)})
    return rows


def images_table(g: Grades, rng: np.random.Generator) -> list[dict]:
    rows = []
    for text in g.graders:
        shown = text + FIGURES
        if FIGURES in text or shown not in g.points:
            continue
        for name in KINDS:
            answers = g.shared([text, shown], (name,))
            if not answers:
                continue
            diff = 100 * np.array([g.share(shown, a) - g.share(text, a) for a in answers])
            value, low, high = mean(diff, g.problems(answers), rng)
            rows.append({"grader": text, "parts": name, "answers": len(answers),
                         "with minus without, % of the part": value, "low": low, "high": high,
                         "mean difference, % of the part": np.abs(diff).mean(),
                         "same points, %": 100 * np.mean([g.points[shown][a] == g.points[text][a] for a in answers]),
                         "note": "control: the figures should change nothing" if name == "no figures" else ""})
    return rows


def leaderboard(g: Grades, rng: np.random.Generator) -> list[dict]:
    """Every model's score as each grader sees it: on the parts without figures, which every model was given; on
    every part the grader graded; and on the parts every grader graded."""
    full = [x for x in g.graders if RETEST not in x]
    everyone = set(g.shared(full, written=False)) if len(full) > 1 else set()
    scopes = [("parts without figures", lambda x, a: g.answers[a]["kind"] == "no figures"),
              ("every part the grader graded", lambda x, a: True),
              ("answers every grader graded", lambda x, a: a in everyone)]
    rows = []
    for scope, keep in scopes:
        for grader in g.graders:
            by_model = defaultdict(list)
            for a in g.points[grader]:
                if keep(grader, a):
                    by_model[g.answers[a]["model"]].append(a)
            scored = []
            for model, answers in by_model.items():
                got = np.array([g.points[grader][a] for a in answers])
                top = np.array([g.answers[a]["max"] for a in answers])
                value, low, high = ratio(got, top, g.problems(answers), rng)
                scored.append({"scope": scope, "grader": grader, "model": model, "score": 100 * value,
                               "low": 100 * low, "high": 100 * high, "answers": len(answers),
                               "parts": len({(g.answers[a]["exam_id"], g.answers[a]["item_id"]) for a in answers})})
            for rank, row in enumerate(sorted(scored, key=lambda r: -r["score"]), 1):
                rows.append({**row, "rank": rank})
    return rows


def bias(g: Grades, rng: np.random.Generator) -> list[dict]:
    """A grader's lean: its share minus the median share of the text graders of other families, on the written answers
    at least two of them graded; per model, and for its own family's answers against the rest."""
    text = [x for x in g.graders if FIGURES not in x and RETEST not in x]
    rows = []
    for grader in [x for x in g.graders if RETEST not in x]:
        others = [x for x in text if family(x) != family(grader)]
        lean, answers = [], []
        for a in g.points[grader]:
            if not g.answers[a]["written"]:
                continue
            theirs = [g.share(x, a) for x in others if a in g.points[x]]
            if len(theirs) >= 2:
                lean.append(100 * (g.share(grader, a) - np.median(theirs)))
                answers.append(a)
        if not answers:
            continue
        lean = np.array(lean)
        models = np.array([g.answers[a]["model"] for a in answers])
        for model in sorted(set(models)):
            mine = models == model
            value, low, high = mean(lean[mine], [p for p, m in zip(g.problems(answers), mine) if m], rng)
            rows.append({"grader": grader, "kind": "lean", "model": model, "points above the others, % of the part":
                         value, "low": low, "high": high, "answers": int(mine.sum()),
                         "compared with": ", ".join(others)})
        own = np.array([family(m) == family(grader) for m in models])
        if own.any() and (~own).any():
            # own minus rest on the same draws of problems: a paired difference of two means
            index, n, drawn = draws(g.problems(answers), rng)
            parts = [np.bincount(index, weights=w, minlength=n)[drawn].sum(1)
                     for w in (lean * own, own * 1.0, lean * ~own, ~own * 1.0)]
            with np.errstate(divide="ignore", invalid="ignore"):
                spread = parts[0] / parts[1] - parts[2] / parts[3]
            low, high = np.nanpercentile(spread, [2.5, 97.5])
            rows.append({"grader": grader, "kind": "own family", "model": f"{family(grader)} models",
                         "points above the others, % of the part": lean[own].mean() - lean[~own].mean(),
                         "low": low, "high": high, "answers": int(own.sum()), "compared with": ", ".join(others),
                         "note": "how much more its lean is on its own family's answers than on the others'"})
    return rows


def number(value: str) -> float:
    return float(value) if value not in ("", None) else float("nan")


def percentile(values: np.ndarray, q: float) -> float:
    """The q-th percentile of the known values; nan when none is known, as for grades from before November 2026."""
    known = values[~np.isnan(values)]
    return float(np.percentile(known, q)) if len(known) else float("nan")


def costs(g: Grades) -> list[dict]:
    rows = []
    for grader in g.graders:
        records = g.costs[grader]
        asked = [r for r in records if number(r["attempts"]) > 0]
        seconds = np.array([number(r["seconds"]) for r in asked])
        tokens = np.array([number(r["tokens"]) for r in asked])
        attempts = np.array([number(r["attempts"]) for r in asked])
        parts = {(g.answers[a]["exam_id"], g.answers[a]["item_id"]) for a in g.points[grader]}
        runs = {g.answers[a]["run"] for a in g.points[grader]}
        scope = [a for a, x in g.answers.items() if (x["exam_id"], x["item_id"]) in parts and x["run"] in runs]
        rows.append({
            "grader": grader, "grades": len(records), "graded with a request": len(asked),
            "empty answers, graded 0 without a request": len(records) - len(asked),
            "not graded": sum(a not in g.points[grader] for a in scope),
            "median seconds": percentile(seconds, 50), "90th percentile seconds": percentile(seconds, 90),
            "median tokens": percentile(tokens, 50), "90th percentile tokens": percentile(tokens, 90),
            "grades needing more than one attempt, %": 100 * (attempts > 1).mean() if len(attempts) else np.nan,
            "note": "not graded: answers to the parts it graded that another grader graded and it did not"})
    return rows


def disagreements(g: Grades) -> list[dict]:
    full = [x for x in g.graders if RETEST not in x]
    rows = []
    for a, x in g.answers.items():
        graders = [y for y in full if a in g.points[y]]
        if not x["written"] or len(graders) < 2:
            continue
        shares = [g.share(y, a) for y in graders]
        rows.append({"exam_id": x["exam_id"], "item_id": x["item_id"], "model": x["model"], "run": x["run"],
                     "parts": x["kind"], "answer type": "+".join(x["types"]), "max points": x["max"],
                     "graders": len(graders), "spread, % of the part": 100 * (max(shares) - min(shares)),
                     "spread, points": x["max"] * (max(shares) - min(shares)),
                     **{y: g.points[y].get(a, "") for y in g.graders}})
    return sorted(rows, key=lambda r: (-r["spread, % of the part"], -r["graders"]))


# --- output -------------------------------------------------------------------------------------------------------


def write(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (round(float(v), 3) if isinstance(v, (float, np.floating)) else v)
                             for k, v in row.items()})


def summary(g: Grades, tables: dict[str, list[dict]]) -> None:
    written = sum(x["written"] for x in g.answers.values())
    print(f"{len(g.graders)} graders, {sum(len(p) for p in g.points.values()):,} grades of {len(g.answers):,} answers "
          f"({written:,} written) to {len({(x['exam_id'], x['item_id']) for x in g.answers.values()})} parts:")
    def whole(value: float) -> str:
        return "–" if np.isnan(value) else f"{value:,.0f}"

    for row in tables["costs"]:
        print(f"  {row['grader']}: {row['grades']:,} grades, {row['not graded']} not graded, "
              f"median {whole(row['median seconds'])} s and {whole(row['median tokens'])} tokens per request")
    print("\nMean difference between two graders on the written answers they both graded, in % of the part:")
    for i, grader in enumerate(g.graders, 1):
        print(f"  {i:2} {grader}")
    pairs = {(r["grader A"], r["grader B"]): r for r in tables["agreement"] if r["parts"] == "all"}
    print("     " + "".join(f"{i:>6}" for i in range(1, len(g.graders) + 1)))
    for i, a in enumerate(g.graders, 1):
        cells = []
        for b in g.graders:
            row = pairs.get((a, b)) or pairs.get((b, a))
            cells.append(f"{row['mean difference, % of the part']:6.1f}" if row else "     –")
        print(f"  {i:2} " + "".join(cells))
    print()
    for row in tables["alpha"]:
        if row["parts"] == "all":
            print(f"Krippendorff's alpha of the {row['graders']}: {row['alpha']:.2f} "
                  f"[{row['low']:.2f}, {row['high']:.2f}] on {row['answers']:,} written answers")
    for row in tables["images"]:
        print(f"{row['grader']} with minus without the figures, on parts with {row['parts']}: "
              f"{row['with minus without, % of the part']:+.1f} [{row['low']:+.1f}, {row['high']:+.1f}] % of the part"
              f" ({row['answers']} answers)")
    for row in tables["bias"]:
        if row["kind"] == "own family":
            print(f"{row['grader']} on its own family's answers, beyond its lean on the others': "
                  f"{row['points above the others, % of the part']:+.1f} [{row['low']:+.1f}, {row['high']:+.1f}] "
                  f"% of the part ({row['answers']} answers)")
    print("\nRanking on the parts without figures, and the answers it rests on:")
    for grader in g.graders:
        ranked = [r for r in tables["leaderboard"] if r["scope"] == "parts without figures" and r["grader"] == grader]
        print(f"  {grader} ({sum(r['answers'] for r in ranked):,}): {' > '.join(r['model'] for r in ranked)}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Agreement between the graders of a report of pipeline.py.")
    parser.add_argument("report", type=Path, help="a report folder, such as results/v2/_reports/11-exams")
    parser.add_argument("--retest", type=Path, help="a report of a second grading of the same answers")
    args = parser.parse_args(argv)
    if args.retest:
        commits = [json.loads((r / "selection.json").read_text(encoding="utf-8")).get("dataset_commit")
                   for r in (args.report, args.retest)]
        if commits[0] != commits[1]:
            sys.exit(f"The two reports come from different datasets ({commits[0]} and {commits[1]}).")
    g = Grades(args.report, args.retest)
    if len(g.graders) < 2:
        sys.exit(f"{args.report} has the grades of {len(g.graders)} grader; a comparison needs at least two.")
    out = args.report / "graders"
    out.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)
    tables = {"agreement": agreement(g), "alpha": alpha_table(g, rng), "images": images_table(g, rng),
              "leaderboard": leaderboard(g, rng), "bias": bias(g, rng), "costs": costs(g),
              "disagreements": disagreements(g)}
    for name, rows in tables.items():
        if rows:
            write(out / f"{name}.csv", rows)
    summary(g, tables)
    print(f"-> {out}: " + ", ".join(f"{name}.csv" for name, rows in tables.items() if rows))


if __name__ == "__main__":
    main()
