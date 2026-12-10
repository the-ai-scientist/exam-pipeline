"""Where the models lose their points, one level below the charts of analysis.py: on which parts, at which step of
the rubric, in both runs or only in one, and which features of a part go with a lower score.

    uv run python failures.py results/v2/_reports/11-exams --grader "DeepSeek V4.1 Flash with figures"

Reads the report's items.csv and answers.csv for one grader, the grader's grade files for the points of each rubric
criterion, and the question database the report was made from, for each part's place in its problem and whether its
rubric is official or derived. Writes into <report>/failures/<the grader's folder>/:

    answers.csv   one row per answer a model was given: its part, what came back, the points, and the share of each
                  criterion's points it got
    ways.csv      for the strong models and the others, how the answers earn and lose their points (earned, lost on
                  a wrong or partial answer, lost on an empty answer, never received or not graded), by kind of
                  answer, by figures and by exam; drawn in ways_types.png and ways_exams.png
    rubric.csv    per model, the written answers that lost points, by where on the rubric they lost them
    parts.csv     per part, how the strong models did; the parts that every strong model failed come first
    runs.csv      per model, the parts written out and graded in both runs: failed in both, in one, or in neither
    chain.csv     per model, how often a part is failed when the previous part of its problem was failed, and when not
    factors.csv   which features of a part go with a lower score, and with an answer cut off before anything was
                  written, all taken together, across the exams and within each exam

A strong model scores at least STRONG on the parts without figures, the only parts every model was given. A written
answer fails a part when it gets less than half of the points. The criteria of a rubric are the steps of the official
scheme in their order, so where on the rubric an answer lost its points says roughly where it went wrong; since a
result carried forward from the answer's own earlier result earns the points, an answer that lost every step from some
point on did more than carry one slip forward. Intervals are 95% bootstrap intervals over the problems, as in
analysis.py. Every output holds IDs, labels and numbers only, never text from an exam or an answer.
"""

import argparse
import contextlib
import csv
import io
import sys
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

from analysis import (
    BLUE,
    EMPTY,
    LABEL,
    MISSING,
    NUMBER,
    ORANGE,
    SECONDARY,
    SEED,
    SMALL,
    SURFACE,
    Report,
    frame,
    ink_for,
    listing,
    matches,
    short,
    style,
)
from common import BARE_HARNESS, model_folder, read_json, slug
from graders import draws, kind, percentile, write

STRONG = 75.0  # a strong model scores at least this, in %, on the parts without figures
FAILED = 0.5  # a written answer fails a part when it gets less than this share of its points
MIN_STRONG = 3  # a part counts as failed by every strong model only when at least this many wrote an answer to it
FULL = 1 - 1e-9  # a criterion's share at or above this is full marks
# where on the rubric a written answer lost points, for a part with two criteria or more
PROFILES = ("nothing right", "only the last step lost", "one earlier step lost", "the first step and more lost",
            "lost from a later step on", "steps lost here and there")
STRONG_GROUP, OTHER_GROUP = "strong models", "other models"


def profile(shares: list[float]) -> str:
    """Where on the rubric an answer lost points, from the share of each criterion's points it got, in the rubric's
    order; empty for an answer that lost none, and for a part with a single criterion."""
    lost = [n for n, share in enumerate(shares) if share < FULL]
    if len(shares) < 2 or not lost:
        return ""
    if not any(shares):
        return "nothing right"
    if len(lost) == 1:
        return "only the last step lost" if lost[0] == len(shares) - 1 else "one earlier step lost"
    if lost[0] == 0:
        return "the first step and more lost"  # with some points earned on a later step
    if lost == list(range(lost[0], len(shares))):
        return "lost from a later step on"
    return "steps lost here and there"


def database(selection: dict) -> dict[tuple[str, str], dict]:
    """Each part's place in its problem, the points of its rubric's criteria, its language and whether its rubric is
    official or derived, from the question database the report was made from."""
    import exams
    with contextlib.redirect_stdout(io.StringIO()):
        items = exams.load_items([Path(p) for p in selection["paths"]], selection["allow_draft"])
    sources = {}
    for folder in sorted({Path(item["exam_dir"]) for item in items}):
        exam = exams.db.load_exam(folder)
        for _, problem in exams.db.iter_problems(folder):
            for part in problem["parts"]:
                sources[(exam["exam_id"], exams.db.item_id(problem, part))] = part.get("rubric_source", "")
    sizes = Counter((item["exam_id"], item["problem"]) for item in items)
    seen: Counter = Counter()
    parts = {}
    for item in items:  # in the database's order, so the parts of a problem come in their order
        problem = (item["exam_id"], item["problem"])
        seen[problem] += 1
        parts[(item["exam_id"], item["item_id"])] = {
            "position": seen[problem], "parts in problem": sizes[problem], "language": item["language"],
            "criteria": [criterion["points"] for criterion in item["grading"]["rubric"]],
            "rubric": sources.get((item["exam_id"], item["item_id"]), "")}
    return parts


class Answers:
    """Every answer the models of a report were given, for one grader, with its part and its points per criterion."""

    def __init__(self, folder: Path, grader: str | None) -> None:
        self.report = Report(folder, grader)
        r = self.report
        without = [p for p in r.parts if not r.parts[p]["figures"]] or list(r.parts)
        self.scores = {m: r.score(m, without)[0] for m in r.models()}
        self.order = sorted(r.models(), key=lambda m: -self.scores[m])
        self.strong = [m for m in self.order if self.scores[m] >= STRONG]
        self.db = database(r.selection)
        self.harness = r.selection.get("harness", BARE_HARNESS)  # the grades of this report's harness only
        results = folder.resolve().parents[1]  # <results>/_reports/<report>
        rows: dict[tuple, dict] = {}
        self.parts: dict[tuple[str, str], dict] = {}
        with (folder / "items.csv").open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["stale"] or (grader and not matches(grader, row["grader_model"], row["grader_images"])):
                    continue
                part = (row["exam_id"], row["item_id"])
                rows[(short(row["solver_model"]), row["run"], *part)] = row
                self.parts.setdefault(part, {
                    "exam_id": row["exam_id"], "item_id": row["item_id"],
                    "problem": (row["exam_id"], row.get("problem") or row["item_id"]), "kind": kind(row),
                    "answer_type": row["answer_type"], "max": float(row["max_points"]),
                    "question figures": int(row["question_figures"]), "solution figures": int(row["solution_figures"]),
                    **self.db.get(part, {"position": 1, "parts in problem": 1, "language": "", "criteria": [],
                                         "rubric": ""})})
        arrived = set()
        with contextlib.suppress(FileNotFoundError), (folder / "answers.csv").open(encoding="utf-8") as f:
            arrived = {(short(row["solver_model"]), row["run"], row["exam_id"], row["item_id"])
                       for row in csv.DictReader(f)}
        self.rows: list[dict] = []
        for model in self.order:
            for part in sorted(self.parts):
                if not r.given(model, part):
                    continue
                for run in map(str, range(1, r.runs + 1)):
                    key = (model, run, *part)
                    self.rows.append(self._answer(key, rows.get(key), key in arrived, results))

    def _answer(self, key: tuple, row: dict | None, arrived: bool, results: Path) -> dict:
        model, run, exam, item = key
        part = self.parts[(exam, item)]
        answer = {"model": model, "run": run, "exam_id": exam, "item_id": item, "outcome": "", "cut off": "",
                  "points": "", "share": "", "steps": "", "profile": ""}
        if row is None:
            answer["outcome"] = "not graded" if arrived else "never received"
            return answer
        written = row["answer_chars"] != "0"
        share = float(row["points"]) / part["max"]
        answer.update({"points": float(row["points"]), "share": share,
                       "cut off": "yes" if written and row["finish_reason"] in ("time", "length") else "",
                       "outcome": ("empty" if not written else "full marks" if share >= FULL else
                                   "no points" if share == 0 else "some points")})
        if written:
            path = (results / exam / "grades" / model_folder(row["grader_model"], row["grader_images"] == "True")
                    / model_folder(row["solver_model"], row["solver_images"] == "True", self.harness) / f"run{run}"
                    / f"{slug(item)}.json")
            grade = read_json(path)
            criteria = part["criteria"]
            if len(grade["grade"]["steps"]) == len(criteria):
                shares = [step["awarded"] / top for step, top in zip(grade["grade"]["steps"], criteria)]
                answer["steps"] = " ".join(f"{s:g}" for s in shares)
                answer["profile"] = profile(shares)
        return answer

    def written(self, models: list[str]) -> list[dict]:
        return [a for a in self.rows if a["model"] in models and a["outcome"] in ("full marks", "some points",
                                                                                   "no points")]

    def groups(self) -> list[tuple[str, list[str]]]:
        """Each model on its own, then the strong models together and the others together."""
        other = [m for m in self.order if m not in self.strong]
        return [(m, [m]) for m in self.order] + [(STRONG_GROUP, self.strong), (OTHER_GROUP, other)]


# --- the tables ---------------------------------------------------------------------------------------------------


def rubric_table(a: Answers) -> list[dict]:
    """Per model, where on the rubric its written answers lost points, on the parts with two criteria or more; and of
    the points of the first, the middle and the last step, the share it lost."""
    table = []
    for name, models in a.groups():
        answers = [x for x in a.written(models) if x["steps"] and len(x["steps"].split()) >= 2]
        lost = [x for x in answers if x["profile"]]
        counts = Counter(x["profile"] for x in lost)
        row: dict = {"model": name, "written answers": len(answers), "lost points": len(lost)}
        for p in PROFILES:
            row[f"{p}, %"] = 100 * counts[p] / len(lost) if lost else ""
        at = {"first": [0.0, 0.0], "middle": [0.0, 0.0], "last": [0.0, 0.0]}  # lost, available
        for x in answers:
            shares = [float(s) for s in x["steps"].split()]
            criteria = a.parts[(x["exam_id"], x["item_id"])]["criteria"]
            for n, (share, top) in enumerate(zip(shares, criteria)):
                where = "first" if n == 0 else "last" if n == len(shares) - 1 else "middle"
                at[where][0] += (1 - share) * top
                at[where][1] += top
        for where, (gone, top) in at.items():
            row[f"lost on the {where} step, % of its points"] = 100 * gone / top if top else ""
        table.append(row)
    return table


def mean_share(answers: list[dict]) -> float | None:
    return sum(x["share"] for x in answers) / len(answers) if answers else None


def parts_table(a: Answers) -> list[dict]:
    """Per part, how the strong models did on their written answers, and how often they wrote nothing; the parts that
    every strong model failed come first, then the lowest mean."""
    by_part: dict[tuple, list[dict]] = defaultdict(list)
    for x in a.rows:
        by_part[(x["exam_id"], x["item_id"])].append(x)
    table = []
    for key, answers in by_part.items():
        part = a.parts[key]
        means = {}
        for model in a.strong:
            mine = [x for x in answers if x["model"] == model and x["outcome"] in ("full marks", "some points",
                                                                                     "no points")]
            if mine:
                means[model] = mean_share(mine)
        everyone = mean_share([x for x in answers if x["share"] != ""])
        failed = [m for m, s in means.items() if s < FAILED]
        table.append({
            "exam_id": part["exam_id"], "item_id": part["item_id"], "position": part["position"],
            "parts in problem": part["parts in problem"], "kind": part["kind"], "answer_type": part["answer_type"],
            "language": part["language"], "rubric": part["rubric"], "max": part["max"],
            "criteria": len(part["criteria"]), "strong models that wrote": len(means),
            "strong models that failed": len(failed),
            "failed by every strong model": "yes" if len(means) >= MIN_STRONG and len(failed) == len(means) else "",
            "strong mean, %": 100 * sum(means.values()) / len(means) if means else "",
            "strong empty answers": sum(x["outcome"] == "empty" for x in answers if x["model"] in a.strong),
            "every model's mean, %": 100 * everyone if everyone is not None else "",
            "failed by": ", ".join(failed)})
    return sorted(table, key=lambda row: (row["failed by every strong model"] != "yes",
                                          row["strong mean, %"] if row["strong mean, %"] != "" else 101))


def runs_table(a: Answers) -> list[dict]:
    """Per model, the parts written out and graded in both runs: failed in both runs, in one only, or in neither."""
    table = []
    for name, models in a.groups():
        pairs: dict[tuple, dict[str, float]] = defaultdict(dict)
        for x in a.written(models):
            pairs[(x["model"], x["exam_id"], x["item_id"])][x["run"]] = x["share"]
        both = [list(p.values()) for p in pairs.values() if len(p) == 2]
        if not both:
            continue
        failures = [sum(s < FAILED for s in shares) for shares in both]
        twice, once = failures.count(2), failures.count(1)
        table.append({
            "model": name, "parts in both runs": len(both),
            "same points, %": 100 * sum(abs(x - y) < 1e-9 for x, y in both) / len(both),
            "failed in both": twice, "failed in one only": once, "failed in neither": failures.count(0),
            "failures that repeat, %": 100 * twice / (twice + once) if twice + once else "",
            # the same counted over answers: a part failed in both runs holds two failed answers
            "failed answers on parts failed in both runs, %": 200 * twice / (2 * twice + once) if twice + once else "",
            "mean difference, % of the part": 100 * sum(abs(x - y) for x, y in both) / len(both)})
    return table


def chain_table(a: Answers, rng: np.random.Generator) -> list[dict]:
    """Per model, consecutive parts of one problem written out in the same run: how often the later part is failed
    when the earlier one was failed, and when it was not, with the difference and its interval."""
    table = []
    for name, models in a.groups():
        share = {(x["model"], x["run"], x["exam_id"], x["item_id"]): x["share"] for x in a.written(models)}
        order: dict[tuple, list[tuple[int, str]]] = defaultdict(list)
        for exam, item in a.parts:
            part = a.parts[(exam, item)]
            order[part["problem"]].append((part["position"], item))
        before, after, clusters = [], [], []
        for (exam, problem), items in order.items():
            items.sort()
            for (_, first), (_, second) in pairwise(items):
                for model in models:
                    for run in map(str, range(1, a.report.runs + 1)):
                        one, two = share.get((model, run, exam, first)), share.get((model, run, exam, second))
                        if one is not None and two is not None:
                            before.append(one < FAILED)
                            after.append(two < FAILED)
                            clusters.append((exam, problem))
        if not before:
            continue
        b, f = np.array(before, dtype=float), np.array(after, dtype=float)
        index, n, drawn = draws(clusters, rng)
        sums = [np.bincount(index, weights=w, minlength=n)[drawn].sum(1) for w in (f * b, b, f * (1 - b), 1 - b)]
        with np.errstate(divide="ignore", invalid="ignore"):
            diff = 100 * (sums[0] / sums[1] - sums[2] / sums[3])
        p_failed = f[b == 1].mean() if b.any() else float("nan")
        p_passed = f[b == 0].mean() if (b == 0).any() else float("nan")
        table.append({
            "model": name, "pairs": len(b), "after a failed part": int(b.sum()),
            "failed after a failed part, %": 100 * p_failed, "after a passed part": int((1 - b).sum()),
            "failed after a passed part, %": 100 * p_passed, "difference, points": 100 * (p_failed - p_passed),
            "low": percentile(diff, 2.5), "high": percentile(diff, 97.5)})
    return table


# the features of a part in the regression, each as a number per answer: 1 or 0, or log2 of the points. A drawing is
# left out: nearly every drawing has a figure as its solution, so the two terms would split one effect between them.
SIZE = "twice the points"
FACTORS = (
    ("figures in the question", lambda p: float(p["question figures"] > 0)),
    ("the solution is a figure", lambda p: float(p["solution figures"] > 0)),
    ("a calculation", lambda p: float("derivation" in p["answer_type"])),
    ("multiple choice", lambda p: float("choice" in p["answer_type"])),
    ("not the first part of its problem", lambda p: float(p["position"] > 1)),
    (SIZE, lambda p: float(np.log2(p["max"]))),
    ("rubric derived, not official", lambda p: float(p["rubric"] == "derived")),
)
MIN_EMPTY = 20  # fewer empty answers than this in a group, and their regression is left out
GERMAN = ("in German", lambda p: float(p["language"] == "de"))  # the same for every part of an exam
OUTCOMES = (("share of the points, written answers", lambda x: x["outcome"] != "empty", lambda x: x["share"]),
            ("cut off before writing, all answers", lambda x: True, lambda x: float(x["outcome"] == "empty")))


def regression(rows: list[dict], columns: list[tuple[str, np.ndarray]], y: np.ndarray, clusters: list,
               rng: np.random.Generator) -> list[tuple[str, float, float, float]]:
    """Least squares of y on the columns and an intercept, with a 95% interval for each coefficient from drawing the
    problems again with replacement."""
    x = np.column_stack([np.ones(len(rows))] + [values for _, values in columns])
    coef = np.linalg.lstsq(x, y, rcond=None)[0]
    index, n, drawn = draws(clusters, rng)
    members = [np.flatnonzero(index == c) for c in range(n)]
    boot = np.empty((len(drawn), x.shape[1]))
    for d, chosen in enumerate(drawn):
        pick = np.concatenate([members[c] for c in chosen])
        boot[d] = np.linalg.lstsq(x[pick], y[pick], rcond=None)[0]
    return [(name, float(coef[k + 1]), percentile(boot[:, k + 1], 2.5), percentile(boot[:, k + 1], 97.5))
            for k, (name, _) in enumerate(columns)]


def factors_table(a: Answers, rng: np.random.Generator) -> list[dict]:
    """For the strong models and for the others: what each feature of a part adds to the share of the points earned,
    or to the chance of an answer cut off before anything was written, with the model and the other features held
    fixed; across the exams with the language, and within each exam with one term per exam."""
    table = []
    for group, models in a.groups()[-2:]:
        given = [x for x in a.rows if x["model"] in models and x["outcome"] in ("full marks", "some points",
                                                                                 "no points", "empty")]
        for outcome, keep, value in OUTCOMES:
            rows = [x for x in given if keep(x)]
            y = np.array([value(x) for x in rows], dtype=float)
            if not rows or (outcome.startswith("cut off") and y.sum() < MIN_EMPTY):
                continue
            parts = [a.parts[(x["exam_id"], x["item_id"])] for x in rows]
            dummies = [(f"model {m}", np.array([float(x["model"] == m) for x in rows])) for m in models[1:]]
            features = [(name, np.array([f(p) for p in parts])) for name, f in FACTORS]
            exams = sorted({p["exam_id"] for p in parts})
            per_exam = [(f"exam {e}", np.array([float(p["exam_id"] == e) for p in parts])) for e in exams[1:]]
            german = [(GERMAN[0], np.array([GERMAN[1](p) for p in parts]))]
            clusters = [p["problem"] for p in parts]
            # within the exams, a feature the same for every part of each exam is the exam itself: least squares would
            # give it an arbitrary share of the exam terms, so it is left out
            exam_of = np.array([p["exam_id"] for p in parts])
            varying = [(name, v) for name, v in features if any(np.ptp(v[exam_of == e]) > 0 for e in exams)]
            for spec, columns in (("across exams", dummies + features + german),
                                  ("within each exam", dummies + varying + per_exam)):
                values = dict(columns)
                for name, coef, low, high in regression(rows, columns, y, clusters, rng):
                    if name.startswith(("model ", "exam ")):
                        continue
                    with_it = {(p["exam_id"], p["item_id"]) for v, p in zip(values[name], parts) if v or name == SIZE}
                    table.append({"models": group, "outcome": outcome, "comparison": spec, "factor": name,
                                  "effect, points": 100 * coef, "low": 100 * low, "high": 100 * high,
                                  "answers": len(rows), "parts with it": len(with_it)})
    return table


# --- how the answers fail, by kind of part ------------------------------------------------------------------------

# the kind of answer a part asks for, from its answer type: a drawing, whatever comes with it; multiple choice; an
# explanation alone; and otherwise a calculation (a derivation, alone or with an explanation)
KINDS = ("a calculation", "an explanation only", "multiple choice", "a drawing")
FIGURES = ("no figures", "question figures", "solution figures")
FIGURE_LABELS = {"no figures": "no figures", "question figures": "figures in the question",
                 "solution figures": "the solution is a figure"}
WAYS = ("earned", "lost on a wrong or partial answer", "lost on an empty answer (time or token limit)",
        "never received or not graded")
WAY_COLORS = (BLUE, ORANGE, EMPTY, MISSING)  # the colors of the same four parts in analysis.py's points chart
BY = (("kind of answer", lambda p: answer_kind(p["answer_type"])), ("figures", lambda p: p["kind"]),
      ("exam", lambda p: p["exam_id"]))


def answer_kind(answer_type: str) -> str:
    if "drawing" in answer_type:
        return "a drawing"
    if "choice" in answer_type:
        return "multiple choice"
    return "an explanation only" if answer_type == "explanation" else "a calculation"


def ways(a: Answers, answers: list[dict]) -> dict:
    """The maximum points of the answers, split into the points earned and the points lost on wrong or partial
    answers, on empty answers and on answers never received or not graded, in %; and the answers by outcome."""
    points: Counter = Counter()
    for x in answers:
        top = a.parts[(x["exam_id"], x["item_id"])]["max"]
        if x["points"] == "":
            points[WAYS[3]] += top
        elif x["outcome"] == "empty":
            points[WAYS[2]] += top
        else:
            points[WAYS[0]] += x["points"]
            points[WAYS[1]] += top - x["points"]
    total = sum(points.values())
    written = [x for x in answers if x["outcome"] in ("full marks", "some points", "no points")]
    return {"answers": len(answers), "parts": len({(x["exam_id"], x["item_id"]) for x in answers}),
            **{f"{way}, %": 100 * points[way] / total if total else "" for way in WAYS},
            "full marks, % of answers": 100 * sum(x["outcome"] == "full marks" for x in answers) / len(answers),
            "failed though written, % of answers": 100 * sum(x["share"] < FAILED for x in written) / len(answers),
            "empty, % of answers": 100 * sum(x["outcome"] == "empty" for x in answers) / len(answers)}


def ways_table(a: Answers) -> list[dict]:
    """For the strong models and for the others, how their answers earned and lost their points, by the kind of
    answer a part asks for, by its figures and by exam."""
    table = []
    for group, models in a.groups()[-2:]:
        given = [x for x in a.rows if x["model"] in models]
        for by, key in BY:
            values: dict[str, list[dict]] = defaultdict(list)
            for x in given:
                values[key(a.parts[(x["exam_id"], x["item_id"])])].append(x)
            for value, answers in sorted(values.items()):
                table.append({"models": group, "by": by, "group": value, **ways(a, answers)})
    return table


def stacked(ax: plt.Axes, y: float, row: dict) -> None:
    """One bar of the four ways, labelled where a part is wide enough, with the number of answers after it."""
    left = 0.0
    for way, color in zip(WAYS, WAY_COLORS):
        share = row[f"{way}, %"]
        ax.barh(y, share, left=left, height=0.62, color=color, edgecolor=SURFACE, linewidth=1.5)
        if share >= 6:
            ax.text(left + share / 2, y, f"{share:.0f}%", ha="center", va="center", fontsize=NUMBER,
                    color=ink_for(color))
        left += share
    ax.text(101.5, y, f"{row['answers']:,}", va="center", fontsize=SMALL, color=SECONDARY)


SUBTITLE_LINE = 0.25  # inches a line of the subtitle takes


def legend(fig: plt.Figure, top: float) -> None:
    fig.legend([Rectangle((0, 0), 1, 1, color=c) for c in WAY_COLORS], WAYS, ncol=4, frameon=False,
               fontsize=SMALL + 1, loc="upper left", bbox_to_anchor=(0.005, 1 - top / fig.get_figheight()),
               handlelength=1.2, columnspacing=1.2)


def ways_charts(a: Answers, table: list[dict], out: Path) -> None:
    """Two charts of how the answers earned and lost their points: by kind of part for the strong and the other
    models side by side, and by exam for the strong models."""
    style()
    row = {(r["models"], r["by"], r["group"]): r for r in table}
    lines = ([("Kind of answer", None)] + [(k, ("kind of answer", k)) for k in KINDS]
             + [("Figures", None)] + [(FIGURE_LABELS[f], ("figures", f)) for f in FIGURES])
    members = dict(a.groups()[-2:])
    fig, axes = plt.subplots(1, 2, figsize=(13, 0.5 * len(lines) + 3.4), sharey=True)
    for ax, group in zip(axes, (STRONG_GROUP, OTHER_GROUP)):
        for y, (_, key) in enumerate(lines):
            if key and (group, *key) in row:
                stacked(ax, y, row[(group, *key)])
        ax.set_title(group.capitalize(), fontsize=LABEL + 1, loc="left")
        ax.set_xlim(0, 108)
        ax.set_xticks(range(0, 101, 20))
        ax.set_xlabel("share of the maximum points (number of answers after each bar)")
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(range(len(lines)), [label for label, _ in lines])
    for tick, (_, key) in zip(axes[0].get_yticklabels(), lines):
        if key is None:
            tick.set_fontweight("bold")
    axes[0].set_ylim(len(lines) - 0.5, -0.5)
    empty = f"{WAYS[2]}, %"
    solution = row.get((STRONG_GROUP, "figures", "solution figures"))
    none = row.get((STRONG_GROUP, "figures", "no figures"))
    if solution and none:
        strong = (f"The strong models leave {solution[empty]:.0f}% of the points of parts whose solution is a figure "
                  f"unanswered, against {none[empty]:.0f}% on parts without figures")
    else:
        given = [x for x in a.rows if x["model"] in members[STRONG_GROUP]]
        strong = f"The strong models leave {ways(a, given)[empty]:.0f}% of the points unanswered"
    other = ways(a, [x for x in a.rows if x["model"] in members[OTHER_GROUP]])
    unanswered = "almost nothing" if other[empty] < 1 else f"{other[empty]:.0f}% of the points"
    subtitle = (f"{strong};\nthe other models leave {unanswered} unanswered and lose "
                f"{other[f'{WAYS[1]}, %']:.0f}% of the points on wrong or partial answers.")
    groups = " · ".join(f"{group}: {', '.join(members[group])}" for group in (STRONG_GROUP, OTHER_GROUP))
    texts = [m for m in a.order if a.report.text_only(m)]
    reads = "reads" if len(texts) == 1 else "read"
    note = f" · {listing(texts)}, which {reads} no images, answered only the parts without figures" if texts else ""
    below = SUBTITLE_LINE * subtitle.count("\n")  # the legend goes below the last line of the subtitle
    legend(fig, 1.05 + below)
    frame(fig, "How the answers earn and lose their points, by kind of part", subtitle,
          f"{a.report.footer()}\n{groups}{note}", top=1.85 + below, bottom=1.15, left=0.15)
    fig.savefig(out / "ways_types.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    exams = sorted((r for r in table if r["models"] == STRONG_GROUP and r["by"] == "exam"),
                   key=lambda r: -r[f"{WAYS[0]}, %"])
    fig, ax = plt.subplots(figsize=(12, 0.5 * len(exams) + 3.2))
    for y, r in enumerate(exams):
        stacked(ax, y, r)
    ax.set_yticks(range(len(exams)), [a.report.exam_label(r["group"], r["parts"]) for r in exams])
    ax.set_ylim(len(exams) - 0.5, -0.5)
    ax.set_xlim(0, 108)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel("share of the maximum points (number of answers after each bar)")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    legend(fig, 1.05)
    more = sum(r[f"{WAYS[2]}, %"] > r[f"{WAYS[1]}, %"] for r in exams)
    subtitle = (f"On {more} of the {len(exams)} exams the strong models lose more points to empty answers than to wrong "
                "ones.")
    frame(fig, "How the strong models earn and lose their points, by exam", subtitle,
          f"{a.report.footer()}\n{STRONG_GROUP}: {', '.join(a.strong)}", top=1.85, bottom=1.15, left=0.37)
    fig.savefig(out / "ways_exams.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


# --- the summary --------------------------------------------------------------------------------------------------


def number(value, digits: int = 0) -> str:
    return "–" if value == "" or value is None else f"{float(value):.{digits}f}"


def summary(a: Answers, tables: dict[str, list[dict]]) -> None:
    print(f"Strong models (at least {STRONG:g}% on the parts without figures): {', '.join(a.strong)}")
    print("\nHow the answers earn and lose their points, in % of the maximum points: earned | wrong or partial | "
          "empty | missing (answers)")
    for row in tables["ways"]:
        print(f"  {row['models']:13s} {row['by']:14s} {row['group'][:34]:34s} "
              + " | ".join(f"{row[f'{way}, %']:5.1f}" for way in WAYS) + f"  ({row['answers']})")
    print("\nWhere on the rubric the written answers that lost points lost them (parts with 2+ criteria), %:")
    print(f"{'':22s} {'lost':>5s}  " + "  ".join(f"{p[:14]:>14s}" for p in PROFILES) + "   first middle  last")
    for row in tables["rubric"]:
        print(f"{row['model']:22s} {row['lost points']:5d}  "
              + "  ".join(f"{number(row[f'{p}, %']):>14s}" for p in PROFILES) + "   "
              + " ".join(f"{number(row[f'lost on the {w} step, % of its points']):>5s}"
                         for w in ("first", "middle", "last")))
    parts = tables["parts"]
    every = [row for row in parts if row["failed by every strong model"]]
    print(f"\n{len(every)} parts failed by every strong model that wrote an answer (at least {MIN_STRONG}):")
    for kind_, n in Counter(row["kind"] for row in every).most_common():
        print(f"  {n} with {kind_}")
    for row in every:
        print(f"  {row['exam_id']} {row['item_id']} ({row['kind']}, {row['answer_type']}, {row['max']:g} points, "
              f"strong mean {number(row['strong mean, %'])}%, everyone {number(row['every model\'s mean, %'])}%)")
    print("\nParts written out in both runs, per model:")
    for row in tables["runs"]:
        print(f"  {row['model']:22s} {row['parts in both runs']:4d} parts, same points {number(row['same points, %'])}%, "
              f"failed in both {row['failed in both']}, in one only {row['failed in one only']} "
              f"(failures that repeat {number(row['failures that repeat, %'])}%)")
    print("\nThe next part of a problem, failed after a failed part vs after a passed one:")
    for row in tables["chain"]:
        print(f"  {row['model']:22s} {number(row['failed after a failed part, %'])}% of {row['after a failed part']} "
              f"vs {number(row['failed after a passed part, %'])}% of {row['after a passed part']}: "
              f"{number(row['difference, points'])} [{number(row['low'])}, {number(row['high'])}] points")
    print("\nFactors, in points, with the model and the other factors held fixed:")
    for row in tables["factors"]:
        print(f"  {row['models']:13s} | {row['outcome'][:28]:28s} | {row['comparison']:16s} | {row['factor']:34s} "
              f"{number(row['effect, points'], 1):>6s} [{number(row['low'], 1)}, {number(row['high'], 1)}]")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Where the models of a report of pipeline.py lose their points.")
    parser.add_argument("report", type=Path, help="a report folder, such as results/v2/_reports/11-exams")
    parser.add_argument("--grader", help="the grader whose grades to read, by its name in the charts or its model "
                                         "(such as \"DeepSeek V4.1 Flash with figures\"); needed when the report has several")
    args = parser.parse_args(argv)
    a = Answers(args.report, args.grader)
    names = ", ".join(f'"{name}"' for name in sorted(a.report.all_graders))
    if args.grader and not a.report.graded:
        sys.exit(f"No grader {args.grader!r} in {args.report}; it has {names}.")
    if not args.grader and len(a.report.all_graders) > 1:
        sys.exit(f"{args.report} has the grades of several graders: {names}. Choose one with --grader.")
    out = args.report / "failures"
    if args.grader:  # one folder per grader, as in analysis.py
        model, images = next(key for key in a.report.all_graders.values() if matches(args.grader, *key))
        out /= model_folder(model, images == "True")
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    tables = {"answers": a.rows, "ways": ways_table(a), "rubric": rubric_table(a), "parts": parts_table(a),
              "runs": runs_table(a), "chain": chain_table(a, rng), "factors": factors_table(a, rng)}
    for name, rows in tables.items():
        if rows:
            write(out / f"{name}.csv", rows)
    if a.strong and len(a.order) > len(a.strong):  # both panels have models
        ways_charts(a, tables["ways"], out)
    summary(a, tables)
    print(f"\n{len(a.rows)} answers of {len(a.order)} models -> {out}: "
          + ", ".join(f"{name}.csv" for name, rows in tables.items() if rows))


if __name__ == "__main__":
    main()
