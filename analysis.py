"""Charts and statistics of a report: what was measured, and how the models compare overall and per kind of question.

    uv run python analysis.py results/v2/_reports/11-exams --grader "DeepSeek V4.1 Flash with figures"
    uv run python analysis.py results/v1/_reports/11-exams_no-solution-figures

A report graded by several graders is read for one of them, named with --grader, and its charts go into
<report>/analysis/<the grader's folder>/; graders.py compares the graders with each other.

Reads the report's items.csv (one row per grade), answers.csv (one row per answer) and selection.json, and writes into
<report>/analysis/:

    coverage.png     what was measured: the parts, and per model the answers written, cut off, never received or not
                     graded
    overall.png      score per model on the parts without any figure, the only parts every model was given
    points.png       where each model's points went: earned, lost on wrong answers, or never answered
    figures.png      score on the parts without and with figures in the question (or the solution, for a grader shown them)
    types.png        score per kind of answer: calculation, written explanation, multiple choice, and drawing for a
                     grader shown the solution's figures
    by_exam.png      score per exam
    coverage.csv, statistics.csv   the numbers behind the charts

Every part a model was given counts, in every run: an answer cut off before anything was written (at the token or the
time limit) or never received (CSCS ends some requests after five or ten minutes) scores 0. An answer that arrived but
that the grader failed to grade is the grader's failure, not the model's, and is left out of the score; a report
without answers.csv cannot tell it from an answer never received, and counts it as 0. A score is the points earned as
a share of the maximum.
Its 95% interval comes from a bootstrap over the problems, since the parts of one problem share their introduction:
the problems are drawn again with replacement 2,000 times and the score recomputed, so the interval shows how much the
score depends on which problems happen to be in the benchmark, not grader or run-to-run error. Differences between
two models are bootstrapped on the same draws (paired). Scores are results and stay private; results/ is ignored by
git.
"""

import argparse
import contextlib
import csv
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # files only, no window
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.patches import Rectangle

from common import model_folder

DRAWS = 2000  # bootstrap draws
SEED = 0  # so that the intervals are the same every time
MIN_PARTS = 10  # kinds of question with fewer parts are not drawn: their score would mostly be noise
LIMITED = 0.25  # an exam cell is hatched when at least this share of the model's answers were empty or never received

# Font sizes in points, for charts shown on a slide at about 12 inches wide.
TITLE, SUBTITLE, LABEL, NUMBER, SMALL = 18, 13, 12, 11, 10
# The reference palette of the dataviz guide (light mode), and its chart chrome.
SURFACE, INK, SECONDARY, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
BLUE, ORANGE = "#2a78d6", "#eb6834"  # categorical slots 1 and 2: earned and lost on a written answer
EMPTY, MISSING = "#e1e0d9", "#898781"  # the two greys of answers that never came: cut off, and never received
RAMP = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf",
        "#1c5cab", "#184f95", "#104281", "#0d366b"]  # sequential blue, steps 100 to 700

NAMES = {"Kimi-K2.7-Code": "Kimi K2.7", "DeepSeek-V4.1-Flash": "DeepSeek V4.1 Flash",
         "DeepSeek-V4.1-Flash-1017": "DeepSeek V4.1 Flash 1017", "GLM-5.3-Flash": "GLM-5.3 Flash",
         "Qwen3.6-35B-A3B": "Qwen 3.6 35B", "gemma-4-31B-it": "Gemma 4 31B", "Apertus-v1.5-70B": "Apertus v1.5 70B",
         "Apertus-v1.5-8B": "Apertus v1.5 8B", "gpt-oss-120b": "gpt-oss-120b",
         "NVIDIA-Nemotron-3-Super-120B-A12B-BF16": "Nemotron 3 Super", "GLM-5.3": "GLM-5.3"}
RING_LABEL = "written answers only"
# English names of the courses by their folder in the database, whose exam.json files keep the German names
COURSES = {"baustatik-i": "Structural Analysis I", "baustatik-ii": "Structural Analysis II",
           "geodaetische-messtechnik": "Geodetic Metrology", "geologie-und-petrographie": "Geology and Petrography",
           "grundbau": "Foundation Engineering", "hydraulik": "Hydraulics I", "hydrology": "Hydrology",
           "physik-bauing": "Physics", "stahlbeton-i-ii": "Reinforced Concrete I and II",
           "verkehrsplanung-verkehr-i": "Transport Planning", "wasserbau": "Hydraulic Engineering"}
TERMS = {"hs": "autumn", "fs": "spring"}  # Herbst- and Frühjahrssemester


def short(model: str) -> str:
    last = model.split("/")[-1]
    return NAMES.get(last, last)


def course_name(exam: str, fallback: str | None = None) -> str:
    """The exam's course in English, such as Structural Analysis I for baustatik-i_2022_hs; for a course not in
    COURSES the fallback (the name in exam.json), else the folder."""
    folder = exam.split("_", 1)[0]
    return COURSES.get(folder, fallback or folder)


def exam_name(exam: str, fallback: str | None = None) -> str:
    """The exam in English, such as 'Structural Analysis I · autumn 2022' for baustatik-i_2022_hs and 'Reinforced
    Concrete I and II · practice exam 5' for stahlbeton-i-ii_beispiel-5."""
    session = exam.split("_", 1)[1] if "_" in exam else ""
    match = re.fullmatch(r"(\d{4})_(hs|fs)", session)
    when = f"{TERMS[match.group(2)]} {match.group(1)}" if match else session.replace("beispiel-", "practice exam ").replace("-", " ")
    return f"{course_name(exam, fallback)} · {when}" if when else course_name(exam, fallback)


def listing(names: list[str]) -> str:
    """Names joined by commas and a last "and", for a sentence."""
    return ", ".join(names[:-1]) + " and " * (len(names) > 1) + names[-1]


def label(model: str, images: str) -> str:
    """A grader's name in charts and tables, from items.csv's grader_model and grader_images."""
    return short(model) + (" with figures" if images == "True" else "")


def recorded_problems(items: Path) -> dict[tuple[str, str], str]:
    """(exam, item): the problem the part belongs to, as a report's items.csv records it from the database. The item
    id alone does not tell: Hydrology numbers its problems 1.1 to 5.3, so the part before the dot is not the problem."""
    with items.open(encoding="utf-8") as f:
        return {(row["exam_id"], row["item_id"]): row.get("problem") or row["item_id"] for row in csv.DictReader(f)}


def matches(wanted: str, model: str, images: str) -> bool:
    """Whether --grader names this grader, by its label or by its full model name."""
    suffix = " with figures" if images == "True" else ""
    return wanted.lower() in (label(model, images).lower(), (model + suffix).lower())


class Report:
    """A report's grades and parts, scored with every part a model was given in the denominator. A report graded
    by several graders is read for one of them, named by grader, since their grades of the same answer would
    otherwise count as runs."""

    def __init__(self, folder: Path, grader: str | None = None) -> None:
        self.folder = folder
        self.parts: dict[tuple[str, str], dict] = {}
        self.graded: dict[str, dict[tuple[str, str], list[tuple[float, bool]]]] = defaultdict(lambda: defaultdict(list))
        self.graders, self.limits, self.grader_images = set(), set(), set()
        self.all_graders: dict[str, tuple[str, str]] = {}  # label: (grader_model, grader_images), for every grader
        images: dict[str, set[str]] = defaultdict(set)  # model: whether its answers were given the figures
        with (folder / "items.csv").open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                self.all_graders[label(row["grader_model"], row["grader_images"])] = (row["grader_model"],
                                                                                    row["grader_images"])
                if grader and not matches(grader, row["grader_model"], row["grader_images"]):
                    continue
                part = (row["exam_id"], row["item_id"])
                self.parts[part] = {"exam": row["exam_id"], "problem": row.get("problem") or row["item_id"],
                                    "max": float(row["max_points"]), "types": row["answer_type"].split("+"),
                                    "figures": int(row["figures"])}
                if row["stale"]:
                    continue
                self.graded[short(row["solver_model"])][part].append((float(row["points"]), row["answer_chars"] == "0"))
                images[short(row["solver_model"])].add(row["solver_images"])
                self.graders.add(short(row["grader_model"]))
                self.grader_images.add(row["grader_images"])
                if row.get("max_tokens"):
                    self.limits.add(int(row["max_tokens"]))
        both = sorted(model for model, seen in images.items() if len(seen) > 1)
        if both:
            sys.exit(f"{folder}: {', '.join(both)} answered both with and without the figures, and the charts would "
                     "pool the two into one score. Make a report of each in its own results folder.")
        # the answers that arrived, graded or not, on the parts this grader graded: model: part: answers
        self.answered: dict[str, dict[tuple[str, str], int]] = defaultdict(lambda: defaultdict(int))
        self.has_answers = (folder / "answers.csv").exists()
        if self.has_answers:
            with (folder / "answers.csv").open(encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if (row["exam_id"], row["item_id"]) in self.parts:
                        self.answered[short(row["solver_model"])][(row["exam_id"], row["item_id"])] += 1
        self.runs = max([len(runs) for model in self.graded.values() for runs in model.values()]
                        + [n for model in self.answered.values() for n in model.values()], default=1)
        runs = {model: max(len(runs) for runs in parts.values()) for model, parts in self.graded.items()}
        if len(set(runs.values())) > 1:
            print(f"Warning: the models have different numbers of runs ({', '.join(f'{m} {n}' for m, n in sorted(runs.items()))}), "
                  f"and a run a model does not have counts as never received.", file=sys.stderr)
        # what a run without a grade counts as: never received, or (without answers.csv) possibly not graded
        self.missing_label = "never received" + (" or not graded" if not self.has_answers else "")
        selection = folder / "selection.json"
        self.selection = json.loads(selection.read_text(encoding="utf-8")) if selection.exists() else {}
        self.courses, self.funnel = self._database()
        self.rng = np.random.default_rng(SEED)

    def _database(self) -> tuple[dict[str, str], dict | None]:
        """Course names per exam, and how many parts the exams have in all, from the question database the report
        was made from; empty when it cannot be read."""
        try:
            import exams
            with contextlib.redirect_stdout(io.StringIO()):
                items = exams.load_items([Path(p) for p in self.selection["paths"]], self.selection["allow_draft"])
        except (KeyError, OSError, SystemExit, ImportError):
            return {}, None
        mine = {exam for exam, _ in self.parts}
        items = [i for i in items if i["exam_id"] in mine]
        solution = [i for i in items if i["grading"]["solution_figures"]]
        return ({i["exam_id"]: i["question"]["course"] for i in items},
                {"parts": len(items), "exams": len(mine), "solution figures": len(solution),
                 "drawings": sum("drawing" in i["answer_type"] for i in solution)})

    # --- who was given what -------------------------------------------------------------------------------------

    def models(self) -> list[str]:
        return list(self.graded)

    def has_figures(self) -> bool:
        return any(part["figures"] for part in self.parts.values())

    def text_only(self, model: str) -> bool:
        """True for a model that was given only the parts without figures, such as one that reads no images."""
        return self.has_figures() and not any(self.parts[p]["figures"] for p in self.graded[model])

    def given(self, model: str, part: tuple[str, str]) -> bool:
        return not (self.text_only(model) and self.parts[part]["figures"])

    def ungraded(self, model: str, part: tuple[str, str]) -> int:
        """The answers of the model to the part that arrived but that the grader failed to grade."""
        return max(0, self.answered[model].get(part, 0) - len(self.graded[model].get(part, [])))

    def outcome(self, model: str, subset: list) -> dict:
        """Answers and points of a model on the parts of the subset it was given, over all runs; an answer the grader
        failed to grade is counted apart and left out of the maximum."""
        given = [p for p in subset if self.given(model, p)]
        out = {"parts": len(given), "answers": len(given) * self.runs, "written": 0, "empty": 0, "not graded": 0,
               "earned": 0.0, "lost wrong": 0.0, "lost empty": 0.0, "lost missing": 0.0, "not graded points": 0.0,
               "max": 0.0}
        for part in given:
            top = self.parts[part]["max"]
            runs = self.graded[model].get(part, [])
            failed = self.ungraded(model, part)
            out["max"] += top * (self.runs - failed)
            for points, empty in runs:
                out["earned"] += points
                out["empty" if empty else "written"] += 1
                out["lost empty" if empty else "lost wrong"] += top - points
            out["lost missing"] += top * (self.runs - len(runs) - failed)
            out["not graded"] += failed
            out["not graded points"] += top * failed
        out["missing"] = out["answers"] - out["written"] - out["empty"] - out["not graded"]
        return out

    # --- scores and intervals -----------------------------------------------------------------------------------

    def _by_problem(self, model: str, subset: list, written_only: bool) -> dict[tuple[str, str], list[float]]:
        """{(exam, problem): [points, maximum]} over the parts of the subset the model was given."""
        sums: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0.0])
        for part in subset:
            if not self.given(model, part):
                continue
            key = (self.parts[part]["exam"], self.parts[part]["problem"])
            top, runs = self.parts[part]["max"], self.graded[model].get(part, [])
            if written_only:
                for points, empty in runs:
                    if not empty:
                        sums[key][0] += points
                        sums[key][1] += top
            else:
                sums[key][0] += sum(points for points, _ in runs)
                # a run without an answer scores 0; an answer the grader failed to grade is left out
                sums[key][1] += top * (self.runs - self.ungraded(model, part))
        return sums

    def _draws(self, count: int) -> np.ndarray:
        return self.rng.integers(0, count, size=(DRAWS, count))

    def score(self, model: str, subset: list, written_only: bool = False) -> tuple[float, float, float]:
        """(score, low, high) in per cent; nan when the model was given no part of the subset."""
        sums = self._by_problem(model, subset, written_only)
        got = np.array([s[0] for s in sums.values()])
        top = np.array([s[1] for s in sums.values()])
        if not len(top) or top.sum() == 0:
            return float("nan"), float("nan"), float("nan")
        draws = self._draws(len(top))
        totals = top[draws].sum(axis=1)
        shares = 100 * got[draws].sum(axis=1) / np.where(totals > 0, totals, np.nan)
        low, high = np.nanpercentile(shares, [2.5, 97.5])
        return 100 * got.sum() / top.sum(), float(low), float(high)

    def difference(self, a: str, b: str, subset: list) -> tuple[float, float, float, float]:
        """Score of a minus score of b on the same draws of problems: (difference, low, high, share of draws > 0)."""
        sa, sb = self._by_problem(a, subset, False), self._by_problem(b, subset, False)
        keys = sorted(set(sa) | set(sb))
        ga, ta = (np.array([sa[k][i] if k in sa else 0.0 for k in keys]) for i in (0, 1))
        gb, tb = (np.array([sb[k][i] if k in sb else 0.0 for k in keys]) for i in (0, 1))
        draws = self._draws(len(keys))
        diff = 100 * (ga[draws].sum(1) / ta[draws].sum(1) - gb[draws].sum(1) / tb[draws].sum(1))
        low, high = np.percentile(diff, [2.5, 97.5])
        return 100 * (ga.sum() / ta.sum() - gb.sum() / tb.sum()), float(low), float(high), float((diff > 0).mean())

    # --- wording ------------------------------------------------------------------------------------------------

    def footer(self) -> str:
        limits = sorted(self.limits)
        budget = (f"token limit {limits[0]:,}" if len(limits) == 1 else
                  f"token limits {', '.join(f'{x:,}' for x in limits)} mixed" if limits else "")
        seen = "with the figures" if self.grader_images == {"True"} else "text only"
        return (f"{self.runs} run{'s' * (self.runs != 1)} · {budget} · graded by {', '.join(sorted(self.graders))} "
                f"({seen}; graders checked in docs/results/graders.md) · the models are in the same order in "
                "every chart")

    def exam_label(self, exam: str, parts: int) -> str:
        return f"{exam_name(exam, self.courses.get(exam))} · {parts} questions"


# --- drawing ------------------------------------------------------------------------------------------------------


def style() -> None:
    plt.rcParams.update({
        "font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"], "font.size": LABEL,
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "savefig.pad_inches": 0.25,  # a margin around the text that bbox_inches="tight" would crop at the edge
        "axes.edgecolor": GRID, "axes.labelcolor": SECONDARY, "axes.labelsize": LABEL, "text.color": INK,
        "xtick.color": SECONDARY, "ytick.color": INK, "xtick.labelsize": LABEL, "ytick.labelsize": LABEL,
        "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left",
        "axes.titlesize": SUBTITLE, "axes.titleweight": "bold", "axes.titlecolor": INK, "hatch.linewidth": 1.2,
    })


def frame(fig: plt.Figure, title: str, subtitle: str, footer: str, top: float, bottom: float = 0.9,
          left: float | None = None, right: float = 0.97, footer_size: float = SMALL) -> None:
    """Title and subtitle at the top, the footer with the caveats at the bottom, and the plot area between them;
    top and bottom are the inches they take."""
    height = fig.get_figheight()
    fig.text(0.01, 1 - 0.22 / height, title, fontsize=TITLE, fontweight="bold", color=INK, va="top")
    fig.text(0.01, 1 - 0.62 / height, subtitle, fontsize=SUBTITLE, color=SECONDARY, va="top", linespacing=1.4)
    fig.text(0.01, 0.12 / height, footer, fontsize=footer_size, color=SECONDARY, va="bottom", linespacing=1.4)
    fig.subplots_adjust(top=1 - top / height, bottom=bottom / height, right=right, **({"left": left} if left else {}))


def ink_for(color) -> str:
    """White or ink for a label on a colored fill, by the fill's luminance."""
    r, g, b = to_rgb(color)
    return "white" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.5 else INK


def dot_rows(ax: plt.Axes, rows: list[tuple[str, tuple | None, float | None]], label_values: bool) -> None:
    """One row per model: the score as a dot with its interval and, where it differs, the written-only score as a
    ring; a model that was not given all the parts of the row says so."""
    for y, (_, score, ring) in enumerate(rows):
        if score is None or np.isnan(score[0]):
            ax.text(3, y, "not given", va="center", fontsize=SMALL, color=MUTED)
            continue
        s, low, high = score
        ax.plot([low, high], [y, y], color=BLUE, linewidth=2, solid_capstyle="round", zorder=2)
        if ring is not None and abs(ring - s) >= 1:
            ax.scatter([ring], [y], s=70, facecolor=SURFACE, edgecolor=BLUE, linewidth=1.8, zorder=3)
        ax.scatter([s], [y], s=70, color=BLUE, edgecolor=SURFACE, linewidth=1.8, zorder=4)
        if label_values:
            ax.text(min(high, 100) + 1.5, y, f"{s:.0f}", va="center", fontsize=NUMBER, color=SECONDARY)
    ax.set_yticks(range(len(rows)), [name for name, _, _ in rows])
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(0, 104)
    ax.set_xticks(range(0, 101, 20))
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)


def legend_dots(fig: plt.Figure, y_inches: float) -> None:
    handles = [plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=BLUE, linewidth=2),
               plt.Line2D([], [], marker="o", linestyle="", markersize=8, markerfacecolor=SURFACE,
                          markeredgecolor=BLUE, markeredgewidth=1.8)]
    fig.legend(handles, ["score, 95% CI", RING_LABEL], ncol=2, frameon=False, fontsize=LABEL,
               loc="upper left", bbox_to_anchor=(0.005, 1 - y_inches / fig.get_figheight()))


def coverage(r: Report, order: list[str], subset: list, out: Path) -> list[dict]:
    rows = []
    for model in order:
        o = r.outcome(model, subset)
        rows.append({"model": model, "parts given": o["parts"], "answers asked": o["answers"],
                     "written": o["written"], "cut off before anything was written": o["empty"],
                     r.missing_label: o["missing"],
                     **({"not graded by the grader (left out)": o["not graded"]} if r.has_answers else {}),
                     "note": "reads no images: only the questions without figures" if r.text_only(model) else ""})
    with (out / "coverage.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    without = [p for p in subset if not r.parts[p]["figures"]]
    exams_without = len({r.parts[p]["exam"] for p in without})
    f = r.funnel
    if r.grader_images == {"True"}:  # the grader saw the solution's figures, so those parts are graded too
        funnel = (f"{f['parts']} questions in {f['exams']} exams, {f['solution figures']} of them with a solution that "
                  f"is a figure, which the grader was shown ({f['drawings']} ask for a drawing).\n" if f else "")
        shown = "with figures in the question or the solution"
    else:
        funnel = (f"{f['parts']} questions in {f['exams']} exams; {f['solution figures']} are not graded yet, since "
                  f"their solution is a figure ({f['drawings']} of them ask for a drawing);\n" if f else "")
        shown = "with figures in the question"
    funnel += ("All " * bool(f and len(subset) == f["parts"]) +
               f"{len(subset)} are graded: {len(without)} without any figure (from {exams_without} exams) and "
               f"{len(subset) - len(without)} {shown}. A question is one part of an exam problem, with its own points.")
    fig, ax = plt.subplots(figsize=(13, 0.45 * len(rows) + 2.6))
    frame(fig, "Answers asked, written and graded per model", funnel, "", top=1.45, bottom=0.45, left=0.01, right=0.99)
    ax.axis("off")
    header = (["Model", "Questions\ngiven", f"Answers asked\n(× {r.runs} run{'s' * (r.runs != 1)})", "Written out\nand graded",
               "Cut off before\nanything was written", "Never\nreceived" if r.has_answers else "Never received\nor not graded"]
              + (["Not graded\n(left out)"] if r.has_answers else []) + [""])
    cells = [[row["model"], row["parts given"], row["answers asked"], row["written"],
              row["cut off before anything was written"], row[r.missing_label]]
             + ([row["not graded by the grader (left out)"]] if r.has_answers else []) + [row["note"]] for row in rows]
    widths = ([0.15, 0.06, 0.10, 0.09, 0.14, 0.08, 0.09, 0.29] if r.has_answers
              else [0.15, 0.07, 0.11, 0.09, 0.16, 0.13, 0.29])
    wider = max(0.0, (max(len(row["model"]) for row in rows) - 20) * 0.0075)  # 0.15 holds a name of 20 characters
    widths[0] += wider
    widths[-1] -= wider
    table = ax.table(cellText=cells, colLabels=header, loc="upper left", cellLoc="left", colLoc="left",
                     colWidths=widths)
    table.auto_set_font_size(False)
    table.set_fontsize(LABEL)
    table.scale(1, 1.9)
    for (i, j), cell in table.get_celld().items():
        cell.set_edgecolor(GRID)
        cell.set_linewidth(1)
        cell.visible_edges = "B"
        if i == 0:
            cell.set_text_props(color=SECONDARY, fontsize=SMALL + 1)
            cell.set_height(cell.get_height() * 1.5)
        elif j == len(header) - 1:
            cell.set_text_props(color=SECONDARY, fontsize=SMALL + 1)
    fig.savefig(out / "coverage.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    return rows


def overall(r: Report, order: list[str], subset: list, out: Path, stats: list[dict]) -> None:
    without = [p for p in subset if not r.parts[p]["figures"]]
    exams_all = sorted({r.parts[p]["exam"] for p in subset})
    exams_without = {r.parts[p]["exam"] for p in without}
    missing = [course_name(e, r.courses.get(e)) for e in exams_all if e not in exams_without]
    ranked = sorted(order, key=lambda m: -r.score(m, without)[0])
    tied = [ranked[0]]
    for model in ranked[1:]:
        d, low, high, above = r.difference(ranked[0], model, without)
        stats.append({"chart": "difference", "category": f"no figures: {ranked[0]} minus {model}", "model": model,
                      "score": d, "low": low, "high": high, "share of draws above 0": round(above, 3)})
        if low <= 0:
            tied.append(model)
    rows = []
    for model in order:
        score = r.score(model, without)
        stats.append({"chart": "overall", "category": "no figures", "model": model, "score": score[0],
                      "low": score[1], "high": score[2], "parts": r.outcome(model, without)["parts"]})
        rows.append((model, score, None))
    subtitle = (f"The only questions every model was given: {len(without)} questions from {len(exams_without)} of the "
                f"{len(exams_all)} exams, mostly the easier ones."
                + (f"\nThe exams without them: {', '.join(missing)}." if missing else ""))
    others = [m for m in tied if m != ranked[0]]
    if others:
        subtitle += (f"\n{listing(others)} cannot be told apart from {ranked[0]}: the 95% "
                     + ("interval of the paired difference includes" if len(others) == 1
                        else "intervals of the paired differences include") + " 0.")
    fig, ax = plt.subplots(figsize=(12, 0.5 * len(rows) + 2.9))
    frame(fig, "Score of each model on the questions without figures", subtitle,
          "Interval: which problems happen to be in the benchmark (2,000 draws), not grader or run-to-run error.",
          top=1.55, bottom=1.0)
    dot_rows(ax, rows, label_values=True)
    ax.set_xlabel("score, % of the maximum points")
    fig.savefig(out / "overall.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def points(r: Report, order: list[str], subset: list, out: Path, stats: list[dict]) -> None:
    """Where each model's points went. A bar is the maximum points of the parts over the runs, without the answers
    the grader failed to grade, which are left out of the score too; they get a hatched segment of their own only
    when they are at least 1% of some model's answers. A model given only some of the parts has the rest of its bar
    marked as not given, with its score on the parts it was given."""
    outcomes = {model: r.outcome(model, subset) for model in order}
    images = [m for m in order if not r.text_only(m)]
    texts = [m for m in order if r.text_only(m)]
    full = sum(r.parts[p]["max"] for p in subset) * r.runs
    hatched = r.has_answers and any(o["not graded"] >= 0.01 * o["answers"] for o in outcomes.values() if o["answers"])
    keys = ["earned", "lost wrong", "lost empty", "lost missing"] + ["not graded points"] * hatched
    labels = {"earned": "earned", "lost wrong": "lost on wrong or partial answers",
              "lost empty": "lost on empty answers (cut off before any answer text)", "lost missing": r.missing_label,
              "not graded points": "not graded (left out of the score)"}
    colors = {"earned": BLUE, "lost wrong": ORANGE, "lost empty": EMPTY, "lost missing": MISSING}
    # the statistics keep the shares of the full maximum and their former names, which other scripts may read
    names = {"earned": "earned", "lost wrong": "lost on a wrong or partial answer",
             "lost empty": "cut off before anything was written (token or time limit)",
             "lost missing": r.missing_label, "not graded points": "not graded by the grader (left out of the score)"}
    rows = [(m, i) for i, m in enumerate(images)] + [(m, len(images) + 0.6 + i) for i, m in enumerate(texts)]
    fig, ax = plt.subplots(figsize=(12, 0.55 * len(rows) + 2.4))
    for model, y in rows:
        o = outcomes[model]
        stats.append({"chart": "points", "category": f"{len(subset)} parts", "model": model,
                      **{f"share {names[k]}": round(100 * o[k] / full, 1)
                         for k in keys[:4] + ["not graded points"] * r.has_answers}})
        bar = full - (0 if hatched else o["not graded points"])
        left = 0.0
        for k in keys:
            share = 100 * o[k] / bar
            if k in colors:
                ax.barh(y, share, left=left, height=0.62, color=colors[k], edgecolor=SURFACE, linewidth=1.5)
            else:
                ax.barh(y, share, left=left, height=0.62, facecolor=SURFACE, edgecolor=MUTED, hatch="///",
                        linewidth=1)
            if share >= 5:
                ax.text(left + share / 2, y, f"{share:.0f}%", ha="center", va="center", fontsize=NUMBER,
                        color=ink_for(colors[k]) if k in colors else SECONDARY)
            left += share
        if left < 99.5:  # a model given only some of the parts
            ax.barh(y, 100 - left, left=left, height=0.62, facecolor=SURFACE, edgecolor=MUTED, linewidth=1)
            ax.text(left + (100 - left) / 2, y, f"not given (reads no images) · {100 * o['earned'] / o['max']:.0f}% "
                    f"of the {o['parts']} questions it was given", ha="center", va="center", fontsize=NUMBER,
                    color=SECONDARY)
    ax.set_yticks([y for _, y in rows], [m for m, _ in rows])
    ax.set_ylim(max(y for _, y in rows) + 0.6, -0.6)
    ax.set_xlim(0, 100)
    ax.set_xlabel(f"share of the maximum points ({len(subset)} questions, {r.runs} run{'s' * (r.runs != 1)})")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    shown = [k for k in keys if any(o[k] > 0 for o in outcomes.values())]
    handles = [Rectangle((0, 0), 1, 1, color=colors[k]) if k in colors else
               Rectangle((0, 0), 1, 1, facecolor=SURFACE, edgecolor=MUTED, hatch="///") for k in shown]
    fig.legend(handles, [labels[k] for k in shown], ncol=4, frameon=False, fontsize=SMALL + 1, loc="upper left",
               bbox_to_anchor=(0.005, 1 - 0.62 / fig.get_figheight()), handlelength=1.2, columnspacing=1.2)
    worse = [m for m in images if outcomes[m]["lost empty"] + outcomes[m]["lost missing"] > outcomes[m]["lost wrong"]]
    empty = "Empty answers" if not any(o["lost missing"] for o in outcomes.values()) else "Empty or missing answers"
    title = (f"{empty} cost {listing(worse)} more points than wrong answers" if 0 < len(worse) <= 3 else
             f"{empty} cost {len(worse)} of the {len(images)} models more points than wrong answers" if worse else
             "Points earned and lost by each model")
    frame(fig, title, "", "", top=0.62 + 0.32 * -(-len(shown) // 4) + 0.4, bottom=0.75)
    fig.savefig(out / "points.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def panels(r: Report, order: list[str], groups: list[tuple[str, list]], title: str, subtitle: str, name: str,
           out: Path, stats: list[dict]) -> None:
    """Dot panels side by side, one per group of parts, the same models in each; a model that was not given all
    parts of a group shows a dash."""
    groups = [(t, parts) for t, parts in groups if len(parts) >= MIN_PARTS] or [(t, p) for t, p in groups if p]
    narrow = len(groups) >= 3  # narrower panels, so that the chart is not shrunk on a slide
    fig, axes = plt.subplots(1, len(groups), figsize=((2.9 if narrow else 4.6) * len(groups) + 2.2,
                                                      0.5 * len(order) + 3.4), sharey=True, squeeze=False)
    for ax, (group, parts) in zip(axes[0], groups):
        rows = []
        for model in order:
            if any(not r.given(model, p) for p in parts):
                rows.append((model, None, None))
                continue
            score = r.score(model, parts)
            ring = r.score(model, parts, written_only=True)[0]
            stats.append({"chart": name, "category": group, "model": model, "score": score[0], "low": score[1],
                          "high": score[2], "parts": len(parts), "score of the written answers": ring})
            rows.append((model, score, ring))
        dot_rows(ax, rows, label_values=False)
        if narrow:
            ax.set_xticks([0, 50, 100])
        ax.set_title(f"{group}{chr(10) if narrow else ' '}({len(parts)} questions)")
        ax.set_xlabel("score, %")
    # inches from the top: under the subtitle, or under the title when there is none
    legend_at = 0.62 + (0.27 * (subtitle.count("\n") + 1) + 0.05 if subtitle else 0)
    frame(fig, title, subtitle, "", top=legend_at + 0.85 + 0.25 * narrow, bottom=0.8, left=0.14)
    legend_dots(fig, legend_at)
    fig.savefig(out / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def by_exam(r: Report, order: list[str], subset: list, out: Path, stats: list[dict]) -> None:
    models = [m for m in order if not r.text_only(m)]
    exams = sorted({r.parts[p]["exam"] for p in subset})
    values = np.full((len(exams), len(models)), np.nan)
    limited = np.zeros_like(values, dtype=bool)
    counts = {}
    for i, exam in enumerate(exams):
        parts = [p for p in subset if r.parts[p]["exam"] == exam]
        counts[exam] = len(parts)
        for j, model in enumerate(models):
            s, low, high = r.score(model, parts)
            o = r.outcome(model, parts)
            values[i, j] = s
            limited[i, j] = o["answers"] and (o["empty"] + o["missing"]) / o["answers"] >= LIMITED
            stats.append({"chart": "by_exam", "category": exam, "model": model, "score": s, "low": low, "high": high,
                          "parts": len(parts), "answers that never came": o["empty"] + o["missing"]})
    sort = np.argsort(-np.nanmean(values, axis=1))
    values, limited = values[sort], limited[sort]
    labels = [r.exam_label(exams[k], counts[exams[k]]) for k in sort]
    cmap = LinearSegmentedColormap.from_list("blue", RAMP)
    fig, ax = plt.subplots(figsize=(12.5, 0.52 * len(exams) + 3.6))
    ax.imshow(values, cmap=cmap, vmin=0, vmax=100, aspect="auto")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            fill = cmap(values[i, j] / 100)
            if limited[i, j]:
                # light hatching, so that the number stays easy to read
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, hatch="//", linewidth=0,
                                       edgecolor=(1, 1, 1, 0.4) if ink_for(fill) == "white" else (0, 0, 0, 0.16)))
            ax.text(j, i, f"{values[i, j]:.0f}", ha="center", va="center", fontsize=NUMBER, color=ink_for(fill),
                    bbox={"boxstyle": "round,pad=0.15", "facecolor": fill, "edgecolor": "none"} if limited[i, j] else None)
    ax.xaxis.tick_top()
    ax.set_xticks(range(len(models)), [m.replace(" ", "\n", 1) for m in models], fontsize=LABEL)
    ax.set_yticks(range(len(labels)), labels)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(models)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(labels)), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2.5)
    ax.tick_params(which="minor", length=0)
    # the docs say in the caption how the rows are sorted, what the hatching means and who is left out
    lines = [f"Rows with fewer than {MIN_PARTS} questions are very uncertain."] * (min(counts.values()) < MIN_PARTS)
    # the column headers take about 0.7 in below the subtitle, whose lines take 0.25 in each
    frame(fig, "Scores by exam (%)", "\n".join(lines), "", top=1.3 + 0.25 * len(lines), bottom=0.3, left=0.33,
          right=0.99)
    with plt.rc_context({"hatch.linewidth": 0.7}):
        fig.savefig(out / "by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Charts and statistics of a report of pipeline.py.")
    parser.add_argument("report", type=Path, help="a report folder, such as results/v2/_reports/11-exams")
    parser.add_argument("--grader", help="the grader whose grades to read, by its name in the charts or its model "
                                         "(such as \"DeepSeek V4.1 Flash with figures\"); needed when the report has several")
    args = parser.parse_args(argv)
    r = Report(args.report, args.grader)
    names = ", ".join(f'"{name}"' for name in sorted(r.all_graders))
    if args.grader and not r.graded:
        sys.exit(f"No grader {args.grader!r} in {args.report}; it has {names}.")
    if not args.grader and len(r.all_graders) > 1:
        sys.exit(f"{args.report} has the grades of several graders, which would count as runs: {names}. "
                 "Choose one with --grader.")
    if len(r.limits) > 1:
        print(f"Warning: the report mixes token limits {sorted(r.limits)}; use one results folder per protocol.")
    subset = sorted(r.parts)
    without = [p for p in subset if not r.parts[p]["figures"]] or subset
    order = sorted(r.models(), key=lambda m: -r.score(m, without)[0])
    out = args.report / "analysis"
    if args.grader:  # one folder per grader, named like its folder of grades
        model, images = next(key for key in r.all_graders.values() if matches(args.grader, *key))
        out /= model_folder(model, images == "True")
    out.mkdir(parents=True, exist_ok=True)
    style()
    stats: list[dict] = []
    coverage(r, order, subset, out)
    overall(r, order, subset, out, stats)
    points(r, order, subset, out, stats)
    seen = r.grader_images == {"True"}  # the grader saw the solution's figures, so those parts are graded too
    where = "in the question or solution" if seen else "in the question"
    panels(r, order, [("No figures", [p for p in subset if not r.parts[p]["figures"]]),
                      (f"Figure {where}", [p for p in subset if r.parts[p]["figures"]])],
           "Scores on questions without and with figures", "", "figures", out, stats)
    kinds = [("Calculation", "derivation"), ("Written explanation", "explanation"), ("Multiple choice", "choice")]
    panels(r, order, [(title, [p for p in subset if kind in r.parts[p]["types"]])
                      for title, kind in kinds + ([("Drawing", "drawing")] if seen else [])],
           "Scores by kind of answer", "", "types", out, stats)
    by_exam(r, order, subset, out, stats)
    first = ["chart", "category", "model", "score", "low", "high", "parts"]
    fields = first + sorted({key for row in stats for key in row} - set(first))
    with (out / "statistics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in stats:
            writer.writerow({k: (round(v, 1) if isinstance(v, float) else v) for k, v in row.items()})
    print(f"{sum(len(v) for m in r.graded.values() for v in m.values())} grades of {len(subset)} parts and "
          f"{len(order)} models -> {out}: coverage.png, overall.png, points.png, figures.png, types.png, by_exam.png, "
          "coverage.csv, statistics.csv")


if __name__ == "__main__":
    main()
