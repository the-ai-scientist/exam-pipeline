#!/usr/bin/env python3
"""How far the graders agree, when several graded the same answers: the comparison from which the grader of the
benchmark is chosen, and the answers that are graded by hand.

    uv run python graders.py results/v2/_reports/11-exams
    uv run python graders.py results/v2/_reports/11-exams
    uv run python graders.py <report> --retest <report of a second grading of the same answers>

Reads the report's items.csv (one row per grade) and writes into <report>/graders/:

    agreement.csv      each pair of graders on the answers both graded: how many points apart they are, which one is
                       more generous, how often they give the same points
    alpha.csv          Krippendorff's alpha of the graders together, overall, on the contested answers, per kind of part
                       and of answer, and of the same models with and without the figures on the same answers
    consensus.csv      how far each grader is from the median of the other graders: closeness, not correctness
    images.csv         each grader that also graded with the figures: with minus without, on the same answers
    leaderboard.csv    the score of every model as each grader sees it
    bias.csv           how much more a grader gives each model than the median of the graders of other families, and
                       whether it favours the answers of its own family over the others' answers to the same part
    costs.csv          seconds, tokens and attempts per grade, and the answers a grader could not grade
    disagreements.csv  every written answer with the points of each grader, the most disputed first
    ranking.png        the models' scores under each complete grader, without figures and on every part they all graded
    consensus.png      each grader's distance from the others
    family.png         each grader's lean on each model's answers, its own family outlined
    images.png         what showing the figures changes, next to the grader's own variation

A grader is a model together with whether it was shown the figures ("Kimi K2.7 with figures"). A grader is complete
when it graded nearly every part of its kind, so not a sample such as GLM-5.3's and not a grading still under way;
the panels of the alpha, consensus and disagreement tables are made of complete graders only. With --retest, the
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
from collections import Counter, defaultdict
from collections.abc import Callable
from itertools import combinations
from pathlib import Path

import numpy as np

from analysis import (BLUE, DRAWS, GRID, INK, LABEL, MUTED, NUMBER, SECONDARY, SEED, SURFACE, frame, ink_for, label,
                      listing, short, style)
import matplotlib.pyplot as plt  # noqa: E402  (after analysis, which chooses the backend that writes files only)
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

KINDS = ("no figures", "question figures", "solution figures")
TEXT_KINDS = ("no figures", "question figures")  # the parts a grader without the figures grades
TYPES = (("calculation", "derivation"), ("written explanation", "explanation"), ("multiple choice", "choice"),
         ("drawing", "drawing"))
FAMILIES = ("deepseek", "qwen", "glm", "kimi", "gpt-oss", "nemotron", "gemma", "apertus")
# what the median of the other graders gave an answer, for the own-family comparison
BANDS = (("nothing", lambda m: m == 0), ("part", lambda m: 0 < m < 1), ("full marks", lambda m: m == 1))
COMPLETE = 0.9  # complete: graded at least this share of the parts that any grader of its kind graded
RETEST = ", second grading"
FIGURES = " with figures"
DISTANCE = "distance from the others' median, % of the part"
SAME_REQUEST = ("the part has no figure, so the request was the same with and without the figures: the difference is "
                "the grader's own variation, as in a second grading")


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

    def __init__(self, report: Path, retest: Path | None = None, run: str | None = "1") -> None:
        self.points: dict[str, dict[tuple, float]] = defaultdict(dict)  # grader: {answer: points}
        self.costs: dict[str, list[dict]] = defaultdict(list)
        self.answers: dict[tuple, dict] = {}  # answer: what is known about it and its part
        self.run = run  # the run whose answers every grader graded; None reads every run
        self._read(report, "")
        if retest:
            self._read(retest, RETEST)
        # text graders first, then those shown the figures, then the second gradings
        self.graders = sorted(self.points, key=lambda g: (RETEST in g, FIGURES in g, g))
        self.text = [x for x in self.graders if FIGURES not in x and RETEST not in x]
        self.shown = [x for x in self.graders if FIGURES in x and RETEST not in x]

    def _read(self, folder: Path, suffix: str) -> None:
        with (folder / "items.csv").open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["stale"] or (self.run and row["run"] != self.run):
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

    def part(self, answer: tuple) -> tuple[str, str]:
        return self.answers[answer]["exam_id"], self.answers[answer]["item_id"]

    def shared(self, graders: list[str], kinds: tuple = KINDS, written: bool = True) -> list[tuple]:
        """The answers that every one of the graders graded, on the parts of the given kinds."""
        first, *rest = graders
        return [a for a in self.points[first] if all(a in self.points[g] for g in rest)
                and self.answers[a]["kind"] in kinds and (self.answers[a]["written"] or not written)]

    def complete(self, graders: list[str], kinds: tuple) -> list[str]:
        """The graders that graded nearly every part of these kinds that any of them graded: not a sample, and not a
        grading still under way."""
        parts = {x: len({self.part(a) for a in self.points[x] if self.answers[a]["kind"] in kinds}) for x in graders}
        most = max(parts.values(), default=0)
        return [x for x in graders if most and parts[x] >= COMPLETE * most]

    def problems(self, answers: list[tuple]) -> list[tuple]:
        return [self.answers[a]["problem"] for a in answers]


# --- statistics ---------------------------------------------------------------------------------------------------


def draws(clusters: list, rng: np.random.Generator) -> tuple[np.ndarray, int, np.ndarray]:
    """The index of each value's cluster, the number of clusters, and DRAWS draws of the clusters with replacement."""
    ids = {c: i for i, c in enumerate(dict.fromkeys(clusters))}
    index = np.array([ids[c] for c in clusters], dtype=int)
    return index, len(ids), rng.integers(0, len(ids), size=(DRAWS, len(ids)))


def percentile(values: np.ndarray, q: float) -> float:
    """The q-th percentile of the known values; nan when none is known, as for grades from before November 2026."""
    known = values[~np.isnan(values)]
    return float(np.percentile(known, q)) if len(known) else float("nan")


def ratio(numerator: np.ndarray, denominator: np.ndarray, clusters: list,
          rng: np.random.Generator) -> tuple[float, float, float]:
    """Sum of the numerators over sum of the denominators, with a 95% interval over the clusters; a mean when the
    denominators are all 1."""
    index, n, drawn = draws(clusters, rng)
    num = np.bincount(index, weights=numerator, minlength=n)[drawn].sum(1)
    den = np.bincount(index, weights=denominator, minlength=n)[drawn].sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        drawn_ratio = np.where(den > 0, num / den, np.nan)
    return float(numerator.sum() / denominator.sum()), percentile(drawn_ratio, 2.5), percentile(drawn_ratio, 97.5)


def mean(values: np.ndarray, clusters: list, rng: np.random.Generator) -> tuple[float, float, float]:
    return ratio(values, np.ones_like(values), clusters, rng)


def alpha_sums(units: list[np.ndarray]) -> np.ndarray:
    """Per unit, each with at least two values: their number, sum and sum of squares, and their disagreement, the sum
    of (a - b)² over the ordered pairs within the unit divided by one less than the number of values."""
    rows = []
    for values in units:
        m, s1, s2 = len(values), values.sum(), (values ** 2).sum()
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
    pairable = [np.asarray(u, dtype=float) for u in units if len(u) >= 2]
    return float(alpha_from(alpha_sums(pairable).sum(0)))


def alpha_draws(units: list[np.ndarray], index: np.ndarray, n: int, drawn: np.ndarray) -> tuple[float, np.ndarray]:
    """Alpha of the units, each with at least two values, and its value on each draw of their clusters."""
    sums = alpha_sums(units)
    per_cluster = np.stack([np.bincount(index, weights=sums[:, j], minlength=n) for j in range(4)], axis=1)
    return float(alpha_from(sums.sum(0))), alpha_from(per_cluster[drawn].sum(1))


def alpha(units: list[np.ndarray], clusters: list, rng: np.random.Generator) -> tuple[float, float, float, int]:
    """(alpha, low, high, units): alpha with a 95% interval over the clusters of the units; nan when all values are
    equal."""
    keep = [i for i, values in enumerate(units) if len(values) >= 2]
    if not keep:
        return float("nan"), float("nan"), float("nan"), 0
    index, n, drawn = draws([clusters[i] for i in keep], rng)
    value, drawn_alpha = alpha_draws([units[i] for i in keep], index, n, drawn)
    return value, percentile(drawn_alpha, 2.5), percentile(drawn_alpha, 97.5), len(keep)


def pearson(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


# --- tables -------------------------------------------------------------------------------------------------------


def agreement(g: Grades, rng: np.random.Generator) -> list[dict]:
    rows = []
    for a, b in combinations(g.graders, 2):
        for name, kinds in [("all", KINDS)] + [(k, (k,)) for k in KINDS]:
            answers = g.shared([a, b], kinds)
            if not answers:
                continue
            pa = np.array([g.points[a][x] for x in answers])
            pb = np.array([g.points[b][x] for x in answers])
            top = np.array([g.answers[x]["max"] for x in answers])
            sa, sb = pa / top, pb / top
            value, low, high = mean(100 * np.abs(sa - sb), g.problems(answers), rng)
            rows.append({"grader A": a, "grader B": b, "parts": name, "answers": len(answers),
                         "mean difference, % of the part": value, "low": low, "high": high,
                         "difference weighted by points, %": 100 * np.abs(pa - pb).sum() / top.sum(),
                         "mean difference, points": np.abs(pa - pb).mean(),
                         "A minus B, % of the part": 100 * (sa - sb).mean(),
                         "same points, %": 100 * (pa == pb).mean(), "correlation": pearson(sa, sb)})
    return rows


def subsets(g: Grades) -> list[tuple[str, Callable[[tuple], bool]]]:
    by_kind = [(k, lambda a, k=k: g.answers[a]["kind"] == k) for k in KINDS]
    by_type = [(title, lambda a, t=t: t in g.answers[a]["types"]) for title, t in TYPES]
    return [("all", lambda a: True)] + by_kind + by_type


def alpha_table(g: Grades, rng: np.random.Generator) -> list[dict]:
    written = [a for a in g.answers if g.answers[a]["written"]]
    rows = []
    for group, pool, kinds in (("text graders", g.text, TEXT_KINDS), ("graders shown the figures", g.shown, KINDS)):
        graders = g.complete(pool, kinds)  # a sample or an unfinished grading would change the panel from answer to answer
        if len(graders) < 2:
            continue
        given = {a: [g.share(x, a) for x in graders if a in g.points[x]] for a in written}

        def contested(a: tuple) -> bool:  # the answers on which the graders' median is neither nothing nor full marks
            return len(given[a]) >= 2 and 0 < float(np.median(given[a])) < 1

        for name, keep in subsets(g) + [("contested", contested)]:
            answers = [a for a in written if keep(a)]
            value, low, high, count = alpha([np.array(given[a]) for a in answers], g.problems(answers), rng)
            if count:
                rows.append({"graders": group, "parts": name, "alpha": value, "low": low, "high": high,
                             "answers": count, "who": ", ".join(graders)})
    return rows + figures_alpha(g, rng)


def figures_alpha(g: Grades, rng: np.random.Generator) -> list[dict]:
    """Alpha of the models that graded both ways, without and with the figures, on the same answers and the same
    draws, since a panel's alpha depends on who is on it."""
    models = [x for x in g.text if x + FIGURES in g.shown]
    if len(models) < 2:
        return []
    shown = [x + FIGURES for x in models]
    rows = []
    for name, kinds in (("all but solution figures", TEXT_KINDS), ("no figures", ("no figures",)),
                        ("question figures", ("question figures",))):
        answers = g.shared(models + shown, kinds)
        if not answers:
            continue
        index, n, drawn = draws(g.problems(answers), rng)
        without, drawn_without = alpha_draws([np.array([g.share(x, a) for x in models]) for a in answers],
                                             index, n, drawn)
        within, drawn_within = alpha_draws([np.array([g.share(x, a) for x in shown]) for a in answers],
                                           index, n, drawn)
        for what, value, drawn_value in (("without the figures", without, drawn_without),
                                         ("with the figures", within, drawn_within),
                                         ("with minus without the figures", within - without,
                                          drawn_within - drawn_without)):
            rows.append({"graders": f"same models and answers, {what}", "parts": name, "alpha": value,
                         "low": percentile(drawn_value, 2.5), "high": percentile(drawn_value, 97.5),
                         "answers": len(answers), "who": ", ".join(models)})
    return rows


def consensus(g: Grades, rng: np.random.Generator) -> list[dict]:
    """Each grader's distance from the median of the complete graders of its kind, on the answers they all graded;
    a grader that is not complete is measured against all of them on the answers it graded."""
    rows = []
    for group, kinds, pool in (("text graders", TEXT_KINDS, g.text), ("graders shown the figures", KINDS, g.shown)):
        panel = g.complete(pool, kinds)
        if len(panel) < 3:
            continue
        answers = g.shared(panel, kinds)
        for grader in pool:
            mine = answers if grader in panel else [a for a in answers if a in g.points[grader]]
            if not mine:
                continue
            others = [x for x in panel if x != grader]
            distance = 100 * np.array([abs(g.share(grader, a) - np.median([g.share(x, a) for x in others]))
                                       for a in mine])
            value, low, high = mean(distance, g.problems(mine), rng)
            rows.append({"graders": group, "grader": grader, "complete": grader in panel, "answers": len(mine),
                         DISTANCE: value, "low": low, "high": high, "compared with": ", ".join(others)})
    return rows


def images_table(g: Grades, rng: np.random.Generator) -> list[dict]:
    rows = []
    for text in g.text:
        shown = text + FIGURES
        if shown not in g.points:
            continue
        for name in KINDS:
            answers = g.shared([text, shown], (name,))
            if not answers:
                continue
            diff = 100 * np.array([g.share(shown, a) - g.share(text, a) for a in answers])
            problems = g.problems(answers)
            apart, apart_low, apart_high = mean(np.abs(diff), problems, rng)
            value, low, high = mean(diff, problems, rng)
            rows.append({"grader": text, "parts": name, "answers": len(answers),
                         "mean difference, % of the part": apart, "low": apart_low, "high": apart_high,
                         "same points, %": 100 * np.mean([g.points[shown][a] == g.points[text][a] for a in answers]),
                         "with minus without, % of the part": value, "with minus without, low": low,
                         "with minus without, high": high, "note": SAME_REQUEST if name == "no figures" else ""})
    return rows


def leaderboard(g: Grades, rng: np.random.Generator, complete: list[str]) -> list[dict]:
    """Every model's score as each grader sees it: on the parts without figures, which every model was given; on
    every part the grader graded, for the models given nearly all of them; and on the answers every complete grader
    graded. A failed grade leaves its answer out, where analysis.py counts it as 0."""
    everyone = [x for x in complete if RETEST not in x]
    shared = set(g.shared(everyone, written=False)) if len(everyone) > 1 else set()
    scopes = [("parts without figures", lambda a: g.answers[a]["kind"] == "no figures"),
              ("every part the grader graded", lambda a: True),
              ("answers every complete grader graded", lambda a: a in shared)]
    rows = []
    for scope, keep in scopes:
        for grader in g.graders:
            by_model = defaultdict(list)
            for a in g.points[grader]:
                if keep(a):
                    by_model[g.answers[a]["model"]].append(a)
            parts = {model: len({g.part(a) for a in answers}) for model, answers in by_model.items()}
            scored = []
            for model, answers in by_model.items():
                if parts[model] < COMPLETE * max(parts.values()):
                    continue  # a model given only some of the parts, such as one that reads no images
                got = np.array([g.points[grader][a] for a in answers])
                top = np.array([g.answers[a]["max"] for a in answers])
                value, low, high = ratio(got, top, g.problems(answers), rng)
                scored.append({"scope": scope, "grader": grader, "complete": grader in complete, "model": model,
                               "score": 100 * value, "low": 100 * low, "high": 100 * high,
                               "answers": len(answers), "parts": parts[model]})
            for rank, row in enumerate(sorted(scored, key=lambda r: -r["score"]), 1):
                rows.append({**row, "rank": rank})
    return rows


def bias(g: Grades, rng: np.random.Generator) -> list[dict]:
    """A grader's lean on a written answer: its share minus the median share of the graders of its kind (text, or
    shown the figures) from families other than its own and the answer's model's; on answers that at least two of them
    graded. Per model, and for its own family's answers against the other models' answers to the same part, within
    each band of what the others gave, since a lean has less room on answers the others give full marks."""
    rows = []
    for grader in g.text + g.shown:
        pool = g.shown if FIGURES in grader else g.text
        leans = {}  # answer: (lean, the others' median)
        for a in g.points[grader]:
            if not g.answers[a]["written"]:
                continue
            others = [x for x in pool if family(x) not in (family(grader), family(g.answers[a]["model"]))
                      and a in g.points[x]]
            if len(others) >= 2:
                median = float(np.median([g.share(x, a) for x in others]))
                leans[a] = (100 * (g.share(grader, a) - median), median)
        if not leans:
            continue
        answers = list(leans)
        lean = np.array([leans[a][0] for a in answers])
        models = np.array([g.answers[a]["model"] for a in answers])
        for model in sorted(set(models)):
            mine = models == model
            value, low, high = mean(lean[mine], [p for p, m in zip(g.problems(answers), mine) if m], rng)
            rows.append({"grader": grader, "kind": "lean", "model": model, "others gave": "anything",
                         "points above the others, % of the part": value, "low": low, "high": high,
                         "answers": int(mine.sum())})
        for band, within in (("anything", lambda m: True),) + BANDS:
            by_part = defaultdict(lambda: ([], []))  # part: (own family's leans, other models' leans)
            for a in answers:
                if within(leans[a][1]):
                    own = family(g.answers[a]["model"]) == family(grader)
                    by_part[(g.part(a), g.answers[a]["problem"])][0 if own else 1].append(leans[a][0])
            pairs = [(np.mean(own) - np.mean(rest), key[1]) for key, (own, rest) in by_part.items() if own and rest]
            if not pairs:
                continue
            value, low, high = mean(np.array([d for d, _ in pairs]), [p for _, p in pairs], rng)
            rows.append({"grader": grader, "kind": "own family", "model": f"{family(grader)} models",
                         "others gave": band, "points above the others, % of the part": value, "low": low,
                         "high": high, "answers": len(pairs),
                         "note": "its lean on its own family's answer minus its lean on the other models' answers to "
                                 "the same part; answers counts the parts"})
    return rows


def number(value: str) -> float:
    return float(value) if value not in ("", None) else float("nan")


def costs(g: Grades) -> list[dict]:
    rows = []
    for grader in g.graders:
        records = g.costs[grader]
        attempts = np.array([number(r["attempts"]) for r in records])
        asked = attempts > 0  # an old report has no attempts, so its grades count in neither column
        seconds = np.array([number(r["seconds"]) for r in records])[asked]
        tokens = np.array([number(r["tokens"]) for r in records])[asked]
        parts = {g.part(a) for a in g.points[grader]}
        runs = {g.answers[a]["run"] for a in g.points[grader]}
        scope = [a for a in g.answers if g.part(a) in parts and g.answers[a]["run"] in runs]
        rows.append({
            "grader": grader, "grades": len(records), "graded with a request": int(asked.sum()),
            "empty answers, graded 0 without a request": int((attempts == 0).sum()),
            "not graded": sum(a not in g.points[grader] for a in scope),
            "median seconds": percentile(seconds, 50), "90th percentile seconds": percentile(seconds, 90),
            "median tokens": percentile(tokens, 50), "90th percentile tokens": percentile(tokens, 90),
            "grades needing more than one attempt, %": 100 * (attempts[asked] > 1).mean() if asked.any() else np.nan,
            "note": "not graded: answers to the parts it graded that another grader graded and it did not, failed or "
                    "not reached yet; tokens: written by the last attempt; seconds depend on the server's load"})
    return rows


def disagreements(g: Grades) -> list[dict]:
    """The written answers that the whole panel of their kind graded: the complete text graders for the parts whose
    solution is not a figure, the complete graders shown the figures for the others; the most disputed first, by the
    standard deviation of the panel's shares."""
    panels = {"text graders": g.complete(g.text, TEXT_KINDS), "graders shown the figures": g.complete(g.shown, KINDS)}
    rows = []
    for a, x in g.answers.items():
        name = "graders shown the figures" if x["kind"] == "solution figures" else "text graders"
        panel = panels[name]
        if not x["written"] or len(panel) < 2 or not all(a in g.points[y] for y in panel):
            continue
        shares = np.array([g.share(y, a) for y in panel])
        rows.append({"exam_id": x["exam_id"], "item_id": x["item_id"], "model": x["model"], "run": x["run"],
                     "parts": x["kind"], "answer type": "+".join(x["types"]), "max points": x["max"],
                     "panel": name, "panel SD, % of the part": 100 * shares.std(),
                     "panel spread, % of the part": 100 * (shares.max() - shares.min()),
                     **{y: g.points[y].get(a, "") for y in g.graders}})
    return sorted(rows, key=lambda r: -r["panel SD, % of the part"])


# --- output -------------------------------------------------------------------------------------------------------


def write(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (round(float(v), 3) if isinstance(v, (float, np.floating)) else v)
                             for k, v in row.items()})


def whole(value: float) -> str:
    return "–" if np.isnan(value) else f"{value:,.0f}"


def interval(row: dict, key: str, low: str = "low", high: str = "high", sign: str = "", digits: int = 1) -> str:
    form = f"{sign}.{digits}f"
    return f"{row[key]:{form}} [{row[low]:{form}}, {row[high]:{form}}]"


def summary(g: Grades, tables: dict[str, list[dict]], complete: list[str]) -> None:
    written = sum(x["written"] for x in g.answers.values())
    print(f"{len(g.graders)} graders, {sum(len(p) for p in g.points.values()):,} grades of {len(g.answers):,} answers "
          f"({written:,} written) to {len({g.part(a) for a in g.answers})} parts:")
    for row in tables["costs"]:
        status = "" if row["grader"] in complete else ", a sample or not finished"
        print(f"  {row['grader']}: {row['grades']:,} grades, {row['not graded']} not graded{status}; median "
              f"{whole(row['median seconds'])} s and {whole(row['median tokens'])} tokens per request")

    print("\nMean difference between two graders on the written answers both graded, in % of the part:")
    for i, grader in enumerate(g.graders, 1):
        print(f"  {i:2} {grader}" + ("" if grader in complete else " (a sample or not finished: other answers)"))
    pairs = {(r["grader A"], r["grader B"]): r for r in tables["agreement"] if r["parts"] == "all"}
    print("     " + "".join(f"{i:>6}" for i in range(1, len(g.graders) + 1)))
    for i, a in enumerate(g.graders, 1):
        cells = []
        for b in g.graders:
            row = pairs.get((a, b)) or pairs.get((b, a))
            cells.append(f"{row['mean difference, % of the part']:6.1f}" if row else "     –")
        print(f"  {i:2} " + "".join(cells))

    print("\nDistance from the median of the other complete graders, % of the part (closeness, not correctness):")
    for row in tables["consensus"]:
        print(f"  {row['grader']}: {interval(row, DISTANCE)} on {row['answers']:,} answers"
              + ("" if row["complete"] else ", not complete"))

    print("\nKrippendorff's alpha (1: always the same points; 0: no closer than chance):")
    for row in tables["alpha"]:
        if row["parts"] in ("all", "contested", "all but solution figures"):
            print(f"  {row['graders']}, {row['parts']}: {interval(row, 'alpha', digits=2)} "
                  f"on {row['answers']:,} answers")

    print("\nWith the figures against without, same grader, same answers (mean difference; same points; with minus "
          "without), % of the part:")
    for row in tables["images"]:
        what = "no figure (same request)" if row["parts"] == "no figures" else row["parts"]
        print(f"  {row['grader']}, {what}: {row['mean difference, % of the part']:.1f}; "
              f"{row['same points, %']:.0f}% same; "
              f"{interval(row, 'with minus without, % of the part', 'with minus without, low', 'with minus without, high', '+')}"
              f" ({row['answers']} answers)")

    print("\nLean on its own family's answers, against the other graders' lean on the same model's answers, "
          "% of the part:")
    lean = {(r["grader"], r["model"]): r for r in tables["bias"] if r["kind"] == "lean"}
    for (grader, model), row in lean.items():
        others = [r[LEAN] for (x, m), r in lean.items() if m == model and x != grader]
        if family(grader) == family(model) and others:
            print(f"  {grader} on {model}: {interval(row, LEAN, sign='+')}; the other graders "
                  f"{min(others):+.1f} to {max(others):+.1f}")

    print("\nRanking on the parts without figures:")
    for grader in g.graders:
        ranked = [r for r in tables["leaderboard"] if r["scope"] == "parts without figures" and r["grader"] == grader]
        note = "" if grader in complete else ", a sample or not finished: other parts"
        print(f"  {grader} ({sum(r['answers'] for r in ranked):,} answers{note}): "
              f"{' > '.join(r['model'] for r in ranked)}")


# --- charts -------------------------------------------------------------------------------------------------------

LEAN = "points above the others, % of the part"
RED, NEUTRAL = "#e34948", "#f0efec"  # the diverging pair of the dataviz guide is blue and red, with a grey midpoint
SCORE =plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=BLUE, linewidth=2)
SOME = plt.Line2D([], [], marker="o", linestyle="", markersize=8, markerfacecolor=SURFACE, markeredgecolor=BLUE,
                  markeredgewidth=1.8)


def reach(values: list[float], step: int = 5) -> float:
    """The half-width of a symmetric axis around 0 that holds every value, in whole steps."""
    return step * max(1, int(np.ceil(max(abs(v) for v in values) / step)))


def rows_axis(ax: plt.Axes, names: list[str], low: float, high: float, zero: bool = False,
              size: int | None = None) -> None:
    """One row per name from the top, a recessive vertical grid, and a line at 0 for a difference; size keeps the
    rows as tall as in a neighbouring panel with more of them."""
    ax.set_yticks(range(len(names)), names)
    ax.set_ylim((size or len(names)) - 0.5, -0.5)
    ax.set_xlim(low, high)
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    if zero:
        ax.axvline(0, color=SECONDARY, linewidth=1.2, zorder=1)


def dot(ax: plt.Axes, y: float, value: float, low: float, high: float, color: str = BLUE,
        hollow: bool = False) -> None:
    """A value with its interval; hollow for a grader that graded only some of the answers."""
    ax.plot([low, high], [y, y], color=color, linewidth=2, solid_capstyle="round", zorder=2)
    fill = {"facecolor": SURFACE, "edgecolor": color} if hollow else {"color": color, "edgecolor": SURFACE}
    ax.scatter([value], [y], s=70, linewidth=1.8, zorder=4, **fill)


def save(fig: plt.Figure, title: str, subtitle: str, footer: str, legend: list[tuple], out: Path, name: str,
         left: float, gap: float = 0.8) -> str:
    """Title, subtitle, the legend under them and the footer, then the file; returns its name. gap is the room in
    inches between the legend and the plot, more for a plot with titles and labels above it."""
    legend_at = 0.62 + 0.27 * (subtitle.count("\n") + 1) + 0.1  # inches from the top
    frame(fig, title, subtitle, footer, top=legend_at + gap, bottom=1.05, left=left)
    if legend:
        fig.legend([h for h, _ in legend], [t for _, t in legend], ncol=len(legend), frameon=False, fontsize=LABEL,
                   loc="upper left", bbox_to_anchor=(0.005, 1 - legend_at / fig.get_figheight()))
    fig.savefig(out / name, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return name


def model_order(leaderboard: list[dict]) -> list[str]:
    """The models from the best to the worst, by their median score over the complete graders on the parts without
    figures."""
    scores = defaultdict(list)
    for r in leaderboard:
        if r["scope"] == "parts without figures" and r["complete"] and RETEST not in r["grader"]:
            scores[r["model"]].append(r["score"])
    return sorted(scores, key=lambda m: -np.median(scores[m]))


def ranking_chart(rows: list[dict], footer: str, out: Path) -> str | None:
    """Every model's score under each complete grader, on the parts without figures and on every part all complete
    graders graded: how far the grader moves a model, against the gaps between neighbouring models."""
    rows = [r for r in rows if RETEST not in r["grader"]]
    left_out = sorted({r["grader"] for r in rows if not r["complete"]})
    panels = []
    for scope, title in (("parts without figures", "Without figures"),
                         ("answers every complete grader graded", "On every part they all graded")):
        scores = defaultdict(dict)  # model: {grader: score}
        for r in rows:
            if r["scope"] == scope and r["complete"]:
                scores[r["model"]][r["grader"]] = r["score"]
        graders = sorted({x for by_grader in scores.values() for x in by_grader})
        if len(graders) >= 2:
            panels.append((title, max(r["parts"] for r in rows if r["scope"] == scope), scores, graders))
    if not panels:
        return None
    models = model_order(rows)
    models += sorted({m for _, _, scores, _ in panels for m in scores} - set(models))
    fig, axes = plt.subplots(1, len(panels), figsize=(6 * len(panels) + 2.4, 0.5 * len(models) + 3.8), sharey=True,
                             squeeze=False)
    orders, gaps, moves, spreads, missing = [], [], [], [], set()
    for ax, (title, parts, scores, graders) in zip(axes[0], panels):
        rows_axis(ax, models, 0, 112)
        ax.set_xticks(range(0, 101, 20))
        for y, model in enumerate(models):
            if model not in scores:
                ax.text(1, y, "–", va="center", fontsize=LABEL, color=MUTED)
                missing.add(model)
                continue
            values = list(scores[model].values())
            ax.scatter(values, [y] * len(values), s=45, color=BLUE, edgecolor=SURFACE, linewidth=1.5, zorder=3)
            spreads.append(max(values) - min(values))
            ax.text(106, y, f"{spreads[-1]:.0f}", va="center", ha="center", fontsize=NUMBER, color=SECONDARY)
        ax.text(106, -0.75, "spread", va="bottom", ha="center", fontsize=NUMBER, color=SECONDARY)
        ax.set_title(f"{title} ({parts} parts)")
        ax.set_xlabel("score, % of the maximum points")
        order = sorted(scores, key=lambda m: -np.median(list(scores[m].values())))
        same = Counter(tuple(sorted(scores, key=lambda m: -scores[m].get(x, -1))) for x in graders).most_common(1)
        orders.append((title.lower(), same[0][1], len(graders)))
        for a, b in zip(order, order[1:]):
            between = [scores[a][x] - scores[b][x] for x in graders if x in scores[a] and x in scores[b]]
            gaps.append(float(np.median(between)))
            moves.append(max(between) - min(between))
    (where, same, count), rest = orders[0], orders[1:]
    subtitle = (f"{where.capitalize()}, {same} of the {count} complete graders give the models the same order"
                + "".join(f"; {w}, {s} of {c}" for w, s, c in rest) + ".\n"
                + (f"The closest neighbours in the order are {min(gaps):.0f} point{'s' * (round(min(gaps)) != 1)} "
                   f"apart, and the grader changes the gap between two neighbours by up to {max(moves):.0f} points;\n"
                   if gaps else "")
                + f"a model's own score moves by up to {max(spreads):.0f} points from one grader to another (spread).")
    if left_out:
        subtitle += (f"\n{listing(left_out)} graded only some of the answers and "
                     f"{'is' if len(left_out) == 1 else 'are'} left out.")
    if missing:
        subtitle += f" A dash: {listing(sorted(missing))} was given only the parts without figures."
    legend = [(plt.Line2D([], [], marker="o", linestyle="", markersize=7, color=BLUE, markeredgecolor=SURFACE),
               "score under one complete grader")]
    return save(fig, "Each model's score under each complete grader", subtitle, footer, legend, out, "ranking.png", 0.13)


def consensus_chart(rows: list[dict], footer: str, out: Path) -> str | None:
    """Each grader's distance from the median of the other complete graders, one panel per kind of grader, with the
    graders that graded only some of the answers below a line."""
    groups = [(name, sorted((r for r in rows if r["graders"] == name), key=lambda r: (not r["complete"], r[DISTANCE])))
              for name in ("text graders", "graders shown the figures")]
    groups = [(name, rs) for name, rs in groups if rs]
    if not groups:
        return None
    size = max(len(rs) for _, rs in groups)
    fig, axes = plt.subplots(1, len(groups), figsize=(6.4 * len(groups) + 1, 0.5 * size + 3.8), squeeze=False)
    high = reach([r["high"] for _, rs in groups for r in rs], 2)
    for ax, (name, rs) in zip(axes[0], groups):
        rows_axis(ax, [r["grader"].replace(FIGURES, "") for r in rs], 0, high, size=size)
        for y, r in enumerate(rs):
            dot(ax, y, r[DISTANCE], r["low"], r["high"], hollow=not r["complete"])
        complete = sum(r["complete"] for r in rs)
        if complete < len(rs):
            ax.axhline(complete - 0.5, color=MUTED, linewidth=1)
        ax.set_title(name.capitalize())
        ax.set_xlabel("mean distance from the others' median, % of the part (lower: closer)")
    fig.subplots_adjust(wspace=0.6)
    subtitle = ("How far a grader's points are from the median of the other complete graders, on average over the "
                "written answers.\nCloser means more typical, not more correct: graders can share a mistake. Below "
                "the line, the graders that graded\nonly some of the answers, measured on those against all the "
                "complete graders.")
    legend = [(SCORE, "complete grader, with its 95% interval"),
              (SOME, "graded only some of the answers (a sample, or not finished)")]
    return save(fig, "How far each grader is from the median of the other graders", subtitle, footer, legend, out, "consensus.png", None)


def family_chart(rows: list[dict], order: list[str], complete: list[str], footer: str, out: Path) -> str | None:
    """Each grader's lean on each model's answers, one panel per kind of grader, since each is compared only with
    graders of its own kind, with the cells of its own family outlined: a grader favours its own family when its
    outlined cell stands above the other graders' cells in the same column."""
    rows = [r for r in rows if r["kind"] == "lean"]
    if not rows:
        return None
    found = {r["model"] for r in rows}
    models = [m for m in order if m in found] + sorted(found - set(order))
    place = {family(m): i for i, m in reversed(list(enumerate(models)))}  # the graders in the order of their models
    graders = sorted(dict.fromkeys(r["grader"] for r in rows), key=lambda x: place.get(family(x), len(models)))
    groups = [(title, [x for x in graders if (FIGURES in x) == shown])
              for title, shown in (("Graders not shown the figures", False), ("Graders shown the figures", True))]
    groups = [(title, names) for title, names in groups if names]
    cells = {(r["grader"], r["model"]): r for r in rows}
    half = reach([r[LEAN] for r in rows], 2)
    colors = LinearSegmentedColormap.from_list("lean", [BLUE, NEUTRAL, RED])
    fig, axes = plt.subplots(len(groups), 1, figsize=(1.3 * len(models) + 4.4, 0.55 * len(graders) + 5.6),
                             squeeze=False, gridspec_kw={"height_ratios": [len(names) for _, names in groups],
                                                         "hspace": 0.55})
    for ax, (title, names) in zip(axes[:, 0], groups):
        for y, grader in enumerate(names):
            for x, model in enumerate(models):
                r = cells.get((grader, model))
                if r is None:
                    ax.text(x, y, "–", ha="center", va="center", fontsize=NUMBER, color=MUTED)
                    continue
                fill = colors((r[LEAN] + half) / (2 * half))
                own = family(grader) == family(model)
                ax.add_patch(Rectangle((x - 0.46, y - 0.42), 0.92, 0.84, facecolor=fill,
                                       edgecolor=INK if own else "none", linewidth=2.2 if own else 0))
                clear = r["low"] > 0 or r["high"] < 0  # the 95% interval excludes 0
                ax.text(x, y, f"{r[LEAN]:+.1f}", ha="center", va="center", fontsize=NUMBER, color=ink_for(fill),
                        fontweight="bold" if clear else "normal")
        ax.set_xlim(-0.5, len(models) - 0.5)
        ax.set_ylim(len(names) - 0.5, -0.5)
        ax.set_xticks(range(len(models)), [m.replace(" ", "\n", 1) for m in models])
        ax.xaxis.tick_top()
        ax.set_yticks(range(len(names)), [x.replace(FIGURES, "") + ("" if x in complete else " (some answers)")
                                          for x in names])
        ax.tick_params(length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_title(f"{title} (rows), compared with each other", loc="left", fontweight="bold")
    axes[0, 0].set_xlabel("Answers of the model (columns)", color=SECONDARY, labelpad=8)
    axes[0, 0].xaxis.set_label_position("top")
    subtitle = ("Each cell: the grader's points on that model's answers minus the median of the other graders in its "
                "panel, leaving out the grader's and\nthe model's developers, in % of the part's maximum points; bold "
                "where the 95% interval excludes 0. A dash: fewer than two graders to compare with.\nOutlined: the model of the "
                "grader's own developer. The grader favours it if that cell is redder than the other graders' cells "
                "in its column\nand than the grader's other cells in its row.")
    legend = [(Patch(facecolor=colors(0.85)), "more points than the other graders"),
              (Patch(facecolor=colors(0.15)), "fewer points"),
              (Patch(facecolor=NEUTRAL, edgecolor=INK, linewidth=2.2), "a model of the grader's own developer")]
    return save(fig, "Points each grader gives each model, compared with the other graders", subtitle, footer,
                legend, out, "family.png", None, gap=2.0)


def images_chart(rows: list[dict], footer: str, out: Path) -> str | None:
    """Each grader with the figures against without, on the same answers: on the parts without figures, where the
    request was the same twice, and on the parts with figures in the question."""
    if not rows:
        return None
    names = [f"{r['grader']}, {'no figure' if r['parts'] == 'no figures' else 'figures in the question'}" for r in rows]
    colors = [MUTED if r["parts"] == "no figures" else BLUE for r in rows]
    fig, (same, change) = plt.subplots(1, 2, figsize=(13, 0.5 * len(rows) + 4.1), sharey=True)
    rows_axis(same, names, 50, 100)
    for y, (r, color) in enumerate(zip(rows, colors)):
        same.scatter([r["same points, %"]], [y], s=70, color=color, edgecolor=SURFACE, linewidth=1.8, zorder=4)
    same.set_title("Same points both times")
    same.set_xlabel("answers given the same points both times, %")
    key = "with minus without, % of the part"
    half = reach([v for r in rows for v in (r["with minus without, low"], r["with minus without, high"])])
    rows_axis(change, names, -half, half, zero=True)
    for y, (r, color) in enumerate(zip(rows, colors)):
        dot(change, y, r[key], r["with minus without, low"], r["with minus without, high"], color=color)
    change.set_title("With minus without the figures")
    change.set_xlabel("mean points with minus without, % of the part")
    subtitle = ("Each grader graded the same answers twice, once shown the figures and once not. On a part without "
                "figures the two\nrequests were identical (grey), so the difference is the grader's own variation; "
                "on a part with figures in the question (blue)\nit adds the effect of seeing them.")
    kept = {k: np.mean([r["same points, %"] for r in rows if r["parts"] == k]) for k in ("no figures", "question figures")
            if any(r["parts"] == k for r in rows)}
    if len(kept) == 2:
        subtitle += (f" The points stay the same for {kept['no figures']:.0f}% of the answers without figures and "
                     f"{kept['question figures']:.0f}% with\nfigures in the question, assuming a grader is as "
                     "consistent on both kinds of part.")
    legend = [(plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=MUTED, linewidth=2),
               "part without figures: the same request twice"),
              (SCORE, "part with figures in the question, with the 95% interval")]
    return save(fig, "The same answers graded with and without the figures", subtitle, footer, legend, out, "images.png", 0.27)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Agreement between the graders of a report of pipeline.py.")
    parser.add_argument("report", type=Path, help="a report folder, such as results/v2/_reports/11-exams")
    parser.add_argument("--retest", type=Path, help="a report of a second grading of the same answers")
    parser.add_argument("--run", default="1", help="the run whose answers the graders are compared on (default 1, "
                                                   "which every grader graded); 'all' for every run")
    args = parser.parse_args(argv)
    if args.retest:
        commits = [json.loads((r / "selection.json").read_text(encoding="utf-8")).get("dataset_commit")
                   for r in (args.report, args.retest)]
        if commits[0] != commits[1]:
            sys.exit(f"The two reports come from different datasets ({commits[0]} and {commits[1]}).")
    g = Grades(args.report, args.retest, None if args.run == "all" else args.run)
    if len(g.graders) < 2:
        sys.exit(f"{args.report} has the grades of {len(g.graders)} grader; a comparison needs at least two.")
    out = args.report / "graders"
    out.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)
    complete = g.complete(g.graders, TEXT_KINDS)
    tables = {"agreement": agreement(g, rng), "alpha": alpha_table(g, rng), "consensus": consensus(g, rng),
              "images": images_table(g, rng), "leaderboard": leaderboard(g, rng, complete), "bias": bias(g, rng),
              "costs": costs(g), "disagreements": disagreements(g)}
    for name, rows in tables.items():
        if rows:
            write(out / f"{name}.csv", rows)
    summary(g, tables, complete)
    style()
    unchecked = "agreement between graders, not correctness (checked in docs/results/graders-v2.md)"
    written = (f"written answers only: an empty answer gets 0 without a request · {unchecked} · 95% intervals: which "
               f"problems happen to be in the benchmark ({DRAWS:,} draws)")
    charts = [ranking_chart(tables["leaderboard"], "every answer counts, an empty one as 0; an answer a grader failed "
                            f"to grade is left out · {unchecked}", out),
              consensus_chart(tables["consensus"], written, out),
              family_chart(tables["bias"], model_order(tables["leaderboard"]), complete, written, out),
              images_chart(tables["images"], written, out)]
    print(f"-> {out}: " + ", ".join([f"{name}.csv" for name, rows in tables.items() if rows]
                                    + [chart for chart in charts if chart]))


if __name__ == "__main__":
    main()
